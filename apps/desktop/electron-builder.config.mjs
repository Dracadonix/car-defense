import { flipFuses, FuseV1Options, FuseVersion } from "@electron/fuses";
import { join } from "node:path";
import process from "node:process";

/** @type {import("electron-builder").Configuration} */
export default {
  appId: "com.dealerdefense.desktop",
  productName: "DealerDefense",
  directories: { output: "release", buildResources: "resources" },
  files: ["dist/**/*", "package.json", "!node_modules/**/*"],
  artifactName: "DealerDefense-${version}-${os}-${arch}.${ext}",
  linux: { target: ["AppImage", "tar.gz"], category: "Finance", executableName: "dealerdefense" },
  win: { target: [{ target: "nsis", arch: ["x64"] }] },
  nsis: { oneClick: false, perMachine: false, allowToChangeInstallationDirectory: true },
  mac: { target: [{ target: "dmg", arch: ["arm64", "x64"] }], category: "public.app-category.finance", hardenedRuntime: true, notarize: Boolean(process.env.APPLE_TEAM_ID) },
  publish: null,
  // Hardens the shipped binary: it cannot be started as plain Node, and its cookies are encrypted.
  afterPack: async ({ appOutDir, packager, electronPlatformName }) => {
    const name = packager.appInfo.productFilename;
    const binary = { darwin: join(`${name}.app`, "Contents", "MacOS", name), win32: `${name}.exe`, linux: packager.executableName }[electronPlatformName];
    await flipFuses(join(appOutDir, binary), {
      version: FuseVersion.V1, resetAdHocDarwinSignature: electronPlatformName === "darwin",
      [FuseV1Options.RunAsNode]: false, [FuseV1Options.EnableCookieEncryption]: true, [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false, [FuseV1Options.EnableNodeCliInspectArguments]: false,
      [FuseV1Options.OnlyLoadAppFromAsar]: true, [FuseV1Options.GrantFileProtocolExtraPrivileges]: false, [FuseV1Options.EnableEmbeddedAsarIntegrityValidation]: electronPlatformName !== "linux",
    });
  },
};
