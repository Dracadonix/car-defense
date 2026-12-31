const BROWSERS: [RegExp, string][] = [[/DealerDefense|Electron/, "DealerDefense app"], [/Edg\//, "Edge"], [/OPR\//, "Opera"], [/Firefox\//, "Firefox"], [/Chrome\//, "Chrome"], [/Safari\//, "Safari"]];
const SYSTEMS: [RegExp, string][] = [[/iPhone|iPad/, "iOS"], [/Android/, "Android"], [/Windows/, "Windows"], [/Mac OS X/, "macOS"], [/Linux/, "Linux"]];
const match = (list: [RegExp, string][], ua: string) => list.find(([re]) => re.test(ua))?.[1];

/** "Chrome on Windows" from a browser's own description of itself. */
export const device = (ua: string): string => [match(BROWSERS, ua) ?? "Unknown browser", match(SYSTEMS, ua)].filter(Boolean).join(" on ");
