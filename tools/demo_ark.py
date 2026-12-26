"""Disposable, in-memory IAM and split bills. Used only by the loopback demo."""
import json
import secrets

import httpx

OWNERS = ("40004004", "50005005")
PROJECT = "demo_film"
RESOURCE = "demo-direct"
TEMPLATE = "demo"
POLICY = "DemoProjectOnly"


class DemoArk:
    def __init__(self):
        self.identities = {}
        self.projects = {}
        self.users = {}
        self.base = set()
        self.grants = set()
        self.models = set()

    def config(self):
        def identity(owner, role):
            access = secrets.token_hex(16)
            self.identities[access] = (owner, role)
            return {"owner_id": owner, "ak": access, "sk": secrets.token_urlsafe(32)}

        template = {"policy": POLICY, "activate": True, "models": {
            "deepseek-v4-pro": "demo-text", "doubao-seedance-2.6": "demo-video",
        }}
        return {
            "volcengine_provision_accounts_json": json.dumps([
                {**identity(owner, "iam"), "templates": {TEMPLATE: template}} for owner in OWNERS]),
            "volcengine_bill_accounts_json": json.dumps([
                {**identity(owner, "read"), "channels": {}} for owner in OWNERS]),
        }

    @staticmethod
    def bills(owner, body):
        assert body["OwnerID"] == [int(owner)]
        day = body["ExpenseDate"]
        rows = []
        for model, unit, quantity, amounts in [
            ("DeepSeek · 模拟", "Token", "120000", ("1.20", "0.90", "0.80")),
            ("Seedance · 模拟", "秒", "5", ("4.75", "3.50", "3.20")),
        ]:
            rows.append({
                "OwnerID": owner, "Project": PROJECT, "ExpenseDate": day, "BillPeriod": day[:7], "Currency": "CNY",
                "Product": "ark_bd", "SplitBillDetailId": day + model, "SplitItemID": RESOURCE, "ConfigName": model,
                "Element": "模拟用量", "Unit": unit, "SplitItemAmount": quantity, "OriginalBillAmount": amounts[0],
                "DiscountBillAmount": amounts[1], "PayableAmount": amounts[2],
            })
        return {"Total": len(rows), "List": rows}

    def respond(self, request):
        access = request.headers["authorization"].split("Credential=", 1)[1].split("/", 1)[0]
        params = request.url.params
        action = params["Action"]
        owner, role = self.identities.get(access, (None, None))
        if role != ("read" if action == "ListSplitBillDetail" else "iam"):
            return httpx.Response(403)
        body = json.loads(request.content) if request.content else {}
        project = owner, params.get("ProjectName")
        user = owner, params.get("UserName") or params.get("PrincipalName")
        data = {}
        if action == "ListSplitBillDetail":
            data = self.bills(owner, body)
        elif action == "GetCallerIdentity":
            data = {"AccountId": owner, "IdentityType": "User", "Trn": f"trn:iam::{owner}:user/demo"}
        elif action == "GetProject":
            if project not in self.projects:
                return httpx.Response(404, json={"ResponseMetadata": {"Error": {"Code": "EntityNotFound"}}})
            data = self.projects[project]
        elif action == "CreateProject" and project not in self.projects:
            data = self.projects[project] = {"AccountID": owner, "ProjectName": project[1],
                                             "Description": params["Description"], "Status": "active"}
        elif action == "GetUser":
            if user not in self.users:
                return httpx.Response(404, json={"ResponseMetadata": {"Error": {"Code": "UserNotExist"}}})
            data = {"User": self.users[user]}
        elif action == "CreateUser" and user not in self.users:
            self.users[user] = {"Id": len(self.users) + 1, "AccountId": owner, "UserName": user[1],
                                "Description": params["Description"]}
            data = {"User": self.users[user]}
        elif action == "ListAttachedUserPolicies" and user in self.users:
            policies = [{"PolicyName": "ArkGlobalInitAccess", "PolicyType": "System"}] if user in self.base else []
            for uid, name in self.grants:
                if user == uid:
                    policies.append({"PolicyName": POLICY, "PolicyType": "Custom",
                                     "PolicyScope": [{"PolicyScopeType": "Project", "ProjectName": name}]})
            data = {"AttachedPolicyMetadata": policies}
        elif action == "AttachUserPolicy" and user in self.users and params["PolicyName"] == "ArkGlobalInitAccess":
            self.base.add(user)
        elif action in ("AttachPolicyInProject", "DetachPolicyInProject") and user in self.users:
            name = params["ProjectName.1"]
            if (owner, name) not in self.projects or params["PolicyName"] != POLICY:
                return httpx.Response(400)
            (self.grants.add if action == "AttachPolicyInProject" else self.grants.discard)((user, name))
        elif action == "GetModelActivation":
            model = body["FoundationModelName"]
            data = {"Item": {"FoundationModelName": model,
                             "State": "Available" if (owner, model) in self.models else "Unavailable"}}
        elif action == "ActivateModels":
            self.models.update((owner, name) for name in body["FoundationModelNames"])
        else:
            return httpx.Response(400)
        return httpx.Response(200, json={"ResponseMetadata": {"Action": action}, "Result": data})
