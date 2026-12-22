export type ArkEndpoints = Record<string, string>;

export const arkEndpointId = /^ep-[0-9]{14}-[a-z0-9]{5}$/;

// TXT files may contain private credentials. Only retain the labelled, validated endpoint IDs.
export function readArkEndpoints(value: unknown, selected?: string[]): ArkEndpoints {
  if (value === undefined) return {};
  const invalid = () => new Error("接入点配置与当前模型不一致，请刷新后重新核对。");
  if (!value || typeof value !== "object" || Array.isArray(value)) throw invalid();
  const result: ArkEndpoints = {};
  for (const [model, id] of Object.entries(value)) {
    if (!/^doubao-seedance-\d+\.\d+(?:-(?:fast|mini|flash))?$/.test(model) || (selected && !selected.includes(model))
        || typeof id !== "string" || !arkEndpointId.test(id) || Object.values(result).includes(id)) throw invalid();
    result[model] = id;
  }
  return result;
}
