// References and licenses shown in the lab's Credits dialog (mirrors CREDITS.md).
window.LAB_CREDITS_HTML = `
<div class="credits">
  <h2 class="ts-title">References and licenses</h2>
  <p class="ts-body-sm ts-muted">Everything this lab borrows, and what it borrows it for.</p>
  <h3 class="ts-heading">Design method</h3>
  <ul>
    <li><a href="https://github.com/pbakaus/impeccable" target="_blank" rel="noreferrer">pbakaus/impeccable</a> (Apache-2.0): PRODUCT.md template, Operate-mode rules, craft floor, contrast and layout detector.</li>
    <li><a href="https://github.com/Leonxlnx/taste-skill" target="_blank" rel="noreferrer">Leonxlnx/taste-skill</a> (MIT): palettes, motion timings, copy rules, spacing and radius scales; the contour and dot terrain technique ported into the field effect.</li>
    <li><a href="https://github.com/nextlevelbuilder/ui-ux-pro-max-skill" target="_blank" rel="noreferrer">nextlevelbuilder/ui-ux-pro-max-skill</a> (MIT): Analytics Dashboard palette, dashboard neutrals, chart choices, UX rules for toasts, tooltips, drawers and forms.</li>
  </ul>
  <h3 class="ts-heading">Visual references (looked at, nothing copied)</h3>
  <ul>
    <li>Apple Embedding Atlas, TensorFlow Embedding Projector, AIID Spatial View: point clouds of embeddings (star map).</li>
    <li>Kaspersky Cyberthreat Live Map: glowing flows of live events (flow particles, links).</li>
    <li>Cloudflare Radar: premium dark data shell (radar direction).</li>
    <li>MIT AI Risk Initiative site: animated contour hero (field effect).</li>
    <li>Linear and Stripe: light-page polish, type and spacing.</li>
  </ul>
  <h3 class="ts-heading">Code libraries (vendored in vendor/)</h3>
  <ul>
    <li><a href="https://github.com/apache/echarts" target="_blank" rel="noreferrer">Apache ECharts 6.1.0</a> (Apache-2.0): charts and the knowledge graph.</li>
    <li><a href="https://github.com/lucide-icons/lucide" target="_blank" rel="noreferrer">Lucide 1.86.0</a> (ISC): icons.</li>
    <li><a href="https://github.com/floating-ui/floating-ui" target="_blank" rel="noreferrer">Floating UI 1.8.0</a> (MIT): tooltip placement.</li>
    <li><a href="https://github.com/kazuhikoarase/qrcode-generator" target="_blank" rel="noreferrer">qrcode-generator 2.0.4</a> (MIT): share-link QR code.</li>
  </ul>
  <h3 class="ts-heading">Fonts (Google Fonts, SIL Open Font License 1.1)</h3>
  <ul>
    <li>Host Grotesk, Manrope, Onest, JetBrains Mono, IBM Plex Mono.</li>
  </ul>
  <h3 class="ts-heading">Data</h3>
  <ul>
    <li><a href="https://incidentdatabase.ai" target="_blank" rel="noreferrer">AI Incident Database</a>, snapshot 2026-11-23 (incident titles, descriptions, report links).</li>
    <li><a href="https://airisk.mit.edu" target="_blank" rel="noreferrer">MIT AI Risk Repository</a> taxonomy (CC BY 4.0).</li>
    <li><a href="https://airisk.mit.edu/ai-risk-mitigations" target="_blank" rel="noreferrer">MIT AI Risk Mitigation Repository</a>, Saeri, Zhao, Slattery et al. (CC BY 4.0).</li>
    <li>All numbers and texts come from the running Risk Radar API (tools/build-demo-data.mjs). The star map is a t-SNE projection of the real incident embeddings (tools/build-incident-map.py); a check is placed at the weighted center of its matches.</li>
  </ul>
</div>`;
