import path from "node:path";
import { Config } from "@remotion/cli/config";

// Serve recorded Playwright clips directly from accord-video/clips/ via staticFile()
Config.setPublicDir(path.resolve(__dirname, "../clips"));
Config.setVideoImageFormat("jpeg");
Config.setOverwriteOutput(true);
