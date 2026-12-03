import fs from "node:fs";
import path from "node:path";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const propsPath = process.argv[2];
const outputPath = process.argv[3];
const publicDir = process.argv[4];

if (!propsPath || !outputPath || !publicDir) {
  console.error("Usage: node render.mjs <props.json> <output.mp4> <public-dir>");
  process.exit(1);
}

const inputProps = JSON.parse(fs.readFileSync(propsPath, "utf8"));
const chrome = process.env.CHROME_EXECUTABLE;
const browserExecutable =
  chrome && fs.existsSync(chrome) ? chrome : undefined;

console.log(
  `Rendering ${inputProps.lessonTitle} (${inputProps.scenes?.length ?? 0} scenes, ` +
    `${inputProps.totalDurationInFrames} frames at ${inputProps.fps} fps)`,
);

const entryPoint = path.resolve("src/index.ts");
const bundleLocation = await bundle({
  entryPoint,
  publicDir: path.resolve(publicDir),
  onProgress: (progress) => {
    if (progress % 20 === 0) {
      console.log(`Bundling: ${progress}%`);
    }
  },
});

const composition = await selectComposition({
  serveUrl: bundleLocation,
  id: "LessonVideo",
  inputProps,
  browserExecutable,
});

console.log(
  `Composition: ${composition.width}x${composition.height}, ` +
    `${composition.durationInFrames} frames, ${composition.fps} fps`,
);

let lastReported = -1;
await renderMedia({
  composition,
  serveUrl: bundleLocation,
  codec: "h264",
  audioCodec: "aac",
  outputLocation: outputPath,
  inputProps,
  browserExecutable,
  crf: 18,
  pixelFormat: "yuv420p",
  imageFormat: "jpeg",
  jpegQuality: 82,
  concurrency: 4,
  onProgress: ({ progress }) => {
    const percent = Math.floor(progress * 100);
    if (percent >= lastReported + 2 || percent === 100) {
      lastReported = percent;
      console.log(`Rendering: ${percent}%`);
    }
  },
});

const size = fs.statSync(outputPath).size;
console.log(`Rendered ${outputPath} (${(size / 1024 / 1024).toFixed(1)} MB)`);
