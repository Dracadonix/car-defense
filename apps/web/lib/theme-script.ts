/** Runs before the first paint, so a light theme never flashes dark. The key matches shared-ui's theme store. */
export const themeScript = `try{var t=localStorage.getItem("dd-theme");if(t==="light"||(t==="system"&&matchMedia("(prefers-color-scheme: light)").matches))document.documentElement.dataset.theme="light"}catch(e){}`;
