import manifest from "./showcase.json";
import type { TocModel } from "./api";

type Topic = { caseId: string; title: string; prompt: string; mode: string };
type Clip = {
  caseId: string; modelId: string; video: string; poster: string; description: string;
  durationSeconds: number; resolution: string; aspectRatio: string; audio: boolean;
  generatedOn: string; processing: string;
};
type Collection = { cases: Topic[]; videos: Clip[] };
export type Example = Topic & { entries: { model: TocModel; clip: Clip }[] };

export const hasExamples = manifest.videos.length > 0;
export const mediaPath = (name: string) => import.meta.env.BASE_URL + "assets/showcase/" + name;

export function examplesFor(models: TocModel[], compare = false, source: Collection = manifest): Example[] {
  if (!source.videos.length) return [];
  const videos = models.filter(model => model.modality === "video");
  if (compare && (videos.length !== models.length || videos.length < 2 || videos.length > 3)) return [];
  return source.cases.flatMap(topic => {
    const entries = videos.flatMap(model => {
      const clip = source.videos.find(v => v.modelId === model.id && v.caseId === topic.caseId);
      return clip ? [{ model, clip }] : [];
    });
    return entries.length && (!compare || entries.length === videos.length) ? [{ ...topic, entries }] : [];
  });
}
