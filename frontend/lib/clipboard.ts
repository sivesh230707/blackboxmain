/** Copy text to the clipboard using the Electron bridge, the async Clipboard API, or a legacy fallback. */
export async function copyText(text: string): Promise<boolean> {
  try {
    const bridgeCopy = window.blackbox?.copyText;
    if (bridgeCopy) {
      const ok = await bridgeCopy(text);
      if (ok !== false) return true;
    }
  } catch {
    /* fall through */
  }
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through */
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    ta.style.top = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}
