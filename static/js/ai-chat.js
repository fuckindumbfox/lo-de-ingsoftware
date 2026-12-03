(function () {
  const form = document.getElementById("ai-chat-form");
  const input = document.getElementById("ai-chat-message");
  const history = document.getElementById("chat-history");

  if (!form || !input || !history) {
    return;
  }

  form.addEventListener("htmx:afterRequest", function () {
    input.value = "";
    history.scrollTop = history.scrollHeight;
  });
})();
