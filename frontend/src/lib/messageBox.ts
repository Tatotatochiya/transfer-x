/**
 * Take someone who pressed "Message …" to where they write. On a wide screen
 * the conversation is already beside the page, so opening its tab changes
 * nothing they can see. Someone who can only read is shown the conversation.
 */
export function goToMessageBox() {
  requestAnimationFrame(() => {
    const panel = document.querySelector<HTMLElement>("[data-conversation]");
    const box = panel?.querySelector("textarea");
    if (box) box.focus();
    else panel?.scrollIntoView({ block: "nearest" });
  });
}
