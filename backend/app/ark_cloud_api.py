"""Fixed Volcano control-plane calls. Caller supplies only server-approved project plans."""
import re
from dataclasses import dataclass

import httpx

from .project_secrets import ProjectKeys
from .volcengine import HOST, IAM_HOST, IAM_VERSION, REGION, VERSION, sign_volcengine_post

BASE_POLICY = "ArkGlobalInitAccess"
PROJECT_ACTIONS = {"GetProject", "CreateProject", "AttachPolicyInProject", "DetachPolicyInProject"}
WRITES = {"CreateUser", "CreateProject", "AttachUserPolicy", "AttachPolicyInProject",
          "DetachPolicyInProject", "ActivateModels"}
ABSENT = {"GetProject": "EntityNotFound", "GetUser": "UserNotExist"}


@dataclass
class CloudIssue(Exception):
    code: str
    uncertain: bool = False


class ArkControl:
    def __init__(self, signer, client, keys: ProjectKeys):
        self.signer = signer
        self.client = client
        self.keys = keys

    async def call(self, action, **params):
        """IAM uses signed GET, including its writes. Never forward a redirect or retry."""
        write = action in WRITES
        try:
            if action in ("GetModelActivation", "ActivateModels"):
                url, body, headers = sign_volcengine_post(
                    action, params, access_key=self.keys.access, secret_key=self.keys.secret,
                    host=HOST, region=REGION, service="ark", version=VERSION,
                )
                reply = await self.client.post(url, content=body, headers=headers)
            else:
                sts = action == "GetCallerIdentity"
                url, headers = self.signer._signed_get_request(
                    action, params, keys=self.keys, service="sts" if sts else "iam",
                    host="sts.volcengineapi.com" if sts else IAM_HOST,
                    version=IAM_VERSION if action in PROJECT_ACTIONS else "2018-01-01",
                )
                reply = await self.client.get(url, headers=headers)
            if reply.status_code in (401, 403):
                raise CloudIssue("forbidden")
            if reply.status_code == 429:
                raise CloudIssue("limited")
            if reply.status_code >= 500 or reply.status_code in (408, 409) or reply.is_redirect:
                raise CloudIssue("upstream", write)
            data = reply.json()
            meta = data.get("ResponseMetadata") or {}
            err = meta.get("Error") or data.get("Error")
            if reply.status_code == 404 and action in ABSENT and (err or {}).get("Code") == ABSENT[action]:
                return None
            if reply.status_code != 200 or err:
                raise CloudIssue("rejected", write and reply.status_code == 200)
            if meta.get("Action", action) != action or not isinstance(data.get("Result"), dict):
                raise CloudIssue("response", write)
            return data["Result"]
        except (httpx.RequestError, TimeoutError):
            raise CloudIssue("network", write) from None
        except (ValueError, AttributeError, TypeError):
            raise CloudIssue("response", write) from None

    async def check_actor(self, owner):
        identity = await self.call("GetCallerIdentity")
        if (str(identity.get("AccountId")) != owner or identity.get("IdentityType") != "User"
                or not re.fullmatch(r"trn:iam::" + owner + r":user/[A-Za-z0-9_.@-]{1,64}",
                                    str(identity.get("Trn", "")))):
            raise CloudIssue("identity")

    async def activated(self, names):
        missing = []
        for name in sorted(set(names)):
            result = await self.call("GetModelActivation", FoundationModelName=name)
            item = result.get("Item")
            if (not isinstance(item, dict) or item.get("FoundationModelName") != name
                    or item.get("State") not in {"Available", "Unavailable"}
                    or item.get("IsDeprecated") or item.get("IsOverdue")):
                raise CloudIssue("model")
            if item["State"] == "Unavailable":
                missing.append(name)
        return missing

    async def policies(self, job, policy):
        result = await self.call("ListAttachedUserPolicies", UserName=job["username"])
        entries = result.get("AttachedPolicyMetadata")
        if not isinstance(entries, list):
            raise CloudIssue("response")
        base = scoped = False
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("PolicyScope") or [], list):
                raise CloudIssue("response")
            scopes = entry.get("PolicyScope") or []
            if not all(isinstance(s, dict) for s in scopes):
                raise CloudIssue("response")
            name = entry.get("PolicyName")
            if name == BASE_POLICY and entry.get("PolicyType") == "System":
                if scopes and any(s.get("PolicyScopeType") != "Global" for s in scopes):
                    raise CloudIssue("policy_scope")
                base = True
            if name == policy and entry.get("PolicyType") == "Custom":
                if not scopes or any(s.get("PolicyScopeType") != "Project" or
                                     s.get("ProjectName") != job["project"] for s in scopes):
                    raise CloudIssue("policy_scope")
                scoped = True
        return base, scoped

    @staticmethod
    def project_owned(item, job, marker):
        if (not item or item.get("Description") != marker or str(item.get("AccountID")) != job["owner_id"]
                or item.get("ProjectName") != job["project"] or item.get("Status", "active") != "active"):
            raise CloudIssue("conflict")

    @staticmethod
    def user_owned(result, job, marker):
        user = (result or {}).get("User") or {}
        uid = str(user.get("Id", ""))
        if (user.get("Description") != marker or str(user.get("AccountId")) != job["owner_id"]
                or user.get("UserName") != job["username"] or not re.fullmatch("[1-9][0-9]{0,31}", uid)
                or (job["user_id"] and job["user_id"] != uid)):
            raise CloudIssue("conflict")
        return uid

    async def apply(self, job, spec, checkpoint, *, inspect_only=False):
        """On recovery read the actual state first. A review pass is strictly read-only."""
        project, username = job["project"], job["username"]
        marker = "star-proxy-" + job["id"]
        creating = job["operation"] == "create"
        suspend = job["operation"] == "suspend"
        writable = creating and not inspect_only
        models = spec["models"].values()
        await self.check_actor(job["owner_id"])
        project_info = await self.call("GetProject", ProjectName=project)
        user_info = await self.call("GetUser", UserName=username)
        if project_info is not None:
            self.project_owned(project_info, job, marker)
        if user_info is not None:
            self.user_owned(user_info, job, marker)
        if job["step"] == "preflight" and (project_info is not None or user_info is not None):
            raise CloudIssue("conflict")
        if not project_info and (user_info or job["user_id"] or job["step"] not in ("preflight", "project")):
            raise CloudIssue("conflict")
        if not user_info and (job["user_id"] or job["step"] not in ("preflight", "project", "user")):
            raise CloudIssue("conflict")
        if not suspend and not inspect_only:
            missing = await self.activated(models)
            if missing and (not creating or not spec["activate"]):
                raise CloudIssue("inactive")
        if project_info is None:
            if not writable:
                raise CloudIssue("incomplete")
            checkpoint("project")
            await self.call("CreateProject", ProjectName=project, Description=marker)
            self.project_owned(await self.call("GetProject", ProjectName=project), job, marker)
        if user_info is None:
            if not writable:
                raise CloudIssue("incomplete")
            checkpoint("user")
            await self.call("CreateUser", UserName=username, Description=marker)
            user_info = await self.call("GetUser", UserName=username)
        uid = self.user_owned(user_info, job, marker)
        checkpoint("permissions", uid)
        base, scoped = await self.policies(job, spec["policy"])
        if not base and not suspend:
            if not writable:
                raise CloudIssue("incomplete")
            checkpoint("base")
            await self.call("AttachUserPolicy", UserName=username, PolicyName=BASE_POLICY, PolicyType="System")
        if scoped == suspend:
            if inspect_only:
                raise CloudIssue("incomplete")
            checkpoint("policy")
            await self.call("DetachPolicyInProject" if suspend else "AttachPolicyInProject",
                            PrincipalName=username, PrincipalType="User", PolicyType="Custom",
                            PolicyName=spec["policy"], **{"ProjectName.1": project})
        checkpoint("verify")
        base, scoped = await self.policies(job, spec["policy"])
        if scoped == suspend or (not suspend and not base):
            raise CloudIssue("permissions_unverified", True)
        if suspend:
            return "suspended"
        checkpoint("models")
        missing = await self.activated(models)
        if missing:
            if not writable or not spec["activate"]:
                raise CloudIssue("inactive")
            checkpoint("activate")
            await self.call("ActivateModels", FoundationModelNames=missing)
            checkpoint("verify_models")
            if await self.activated(models):
                raise CloudIssue("activating", True)
        return "active"
