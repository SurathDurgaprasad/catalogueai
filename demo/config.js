// Optional settings for the CatalogueAI demo page.
//
// apiBase: the address of a CatalogueAI server (for example your free Render service,
// "https://catalogueai.onrender.com"). "Write with Claude" sends one product row there,
// with the visitor's own Claude key in the X-Anthropic-Key header.
// Leave it empty ("") for template mode only: the page then makes no requests to any server.
window.CATALOGUEAI_CONFIG = {
  apiBase: "",
};
