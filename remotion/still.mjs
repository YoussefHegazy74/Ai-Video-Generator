import fs from "node:fs";
import path from "node:path";
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";

const propsPath = process.argv[2];
const publicDir = process.argv[3];
const outputPrefix = process.argv[4];
const frames = process.argv.slice(5).map((value) => Number(value));

const inputProps = JSON.parse(fs.readFileSync(propsPath, "utf8"));
const chrome = process.env.CHROME_EXECUTABLE;
const browserExecutable =
  chrome && fs.existsSync(chrome) ? chrome : undefined;

const bundleLocation = await bundle({
  entryPoint: path.resolve("src/index.ts"),
  publicDir: path.resolve(publicDir),
});
const composition = await selectComposition({
  serveUrl: bundleLocation,
  id: "LessonVideo",
  inputProps,
  browserExecutable,
});

for (const frame of frames) {
  const output = `${outputPrefix}_${frame}.jpg`;
  await renderStill({
    composition,
    serveUrl: bundleLocation,
    output,
    frame,
    inputProps,
    browserExecutable,
    imageFormat: "jpeg",
    jpegQuality: 90,
  });
  console.log(`Wrote ${output}`);
}
