# M8 vendor disclosure curation report

> Generated: 2026-12-07; rules: design/m8-plans/S8.5-curation.md (R1–R14); data: src/risk_radar/knowledge/disclosures/*.yaml, safety_cards.yaml

## Counts

Command output (the count command from S8.5 task 10, step 5):

```
openai {'threat_case': 60, 'self_incident': 25, 'notice': 3} 88 2024-02-14 2026-11-18
anthropic {'self_incident': 9, 'threat_case': 54} 63 2025-04-23 2026-10-23
google {'threat_case': 71} 71 2025-01-29 2026-11-16
microsoft {'threat_case': 29} 29 2024-02-14 2026-12-01
meta {'self_incident': 1, 'threat_case': 33} 34 2024-02-01 2026-08-14
Counter({('openai', 'system_card'): 32, ('google', 'model_card'): 31, ('anthropic', 'system_card'): 22, ('openai', 'addendum'): 16, ('anthropic', 'addendum'): 4, ('openai', 'model_card'): 3, ('anthropic', 'model_card'): 3, ('google', 'framework_report'): 2})
```

| Vendor | threat_case | self_incident | notice | Total | Earliest published | Latest published |
|---|---|---|---|---|---|---|
| openai | 60 | 25 | 3 | 88 | 2024-02-14 | 2026-11-18 |
| anthropic | 54 | 9 | 0 | 63 | 2025-04-23 | 2026-10-23 |
| google | 71 | 0 | 0 | 71 | 2025-01-29 | 2026-11-16 |
| microsoft | 29 | 0 | 0 | 29 | 2024-02-14 | 2026-12-01 |
| meta | 33 | 1 | 0 | 34 | 2024-02-01 | 2026-08-14 |
| **Total** | **247** | **35** | **3** | **285** | 2024-02-01 | 2026-12-01 |

Safety evaluation catalog (113 documents, published 2024-02-01 to 2026-12-02):

| Vendor | system_card | model_card | addendum | framework_report | Total |
|---|---|---|---|---|---|
| openai | 32 | 3 | 16 | 0 | 51 |
| anthropic | 22 | 3 | 4 | 0 | 29 |
| google | 0 | 31 | 0 | 2 | 33 |
| **Total** | **54** | **37** | **20** | **2** | **113** |

### Why the total beats the design estimate

Design doc §3 estimated 150–250 entries across the 5 vendors. We got 285. The extra comes from three places:

- **Google, 71 entries** (plan estimate 25–40): the plan's granularity rule is "one entry per named actor / malware family per report". GTIG's 6 reports name a lot (the 2026-09 one alone has 19), and the same actor shows different activity in different reports, so each report counts separately (APT42, UNC1069, APT41, etc.).
- **OpenAI, 88 entries**: the 25 misalignment reports and 3 notices are each a separate self-reported incident. Pages covering two operations were split in two (Dark Clark and Bogus Bylines on the false-front page). Threat reports count one entry per case in the PDF (11 in the 2024-10 report, 10 in the 2025-06 one).
- **Anthropic, 63 entries**: the September 2026 threat report alone has 41 named cases (7 sections: cyber 5, influence 9, surveillance 10, conventional weapons 6, bio 4, fraud 1, distillation 6).

Microsoft (29) and Meta (34) are within the estimate.

## Source coverage

| Vendor | Report | URL | Entries |
|---|---|---|---|
| openai | Misalignment reports and notices | https://openai.com/safety-alignment/misalignment-reports/ | 28 |
| openai | Disrupting malicious uses of AI: October 2024 | https://openai.com/global-affairs/an-update-on-disrupting-deceptive-uses-of-ai/ | 11 |
| openai | Disrupting malicious uses of AI: June 2025 | https://openai.com/global-affairs/disrupting-malicious-uses-of-ai-june-2025/ | 10 |
| openai | Disrupting malicious uses of AI: February 2026 | https://openai.com/index/disrupting-malicious-ai-uses/ | 8 |
| openai | Disrupting malicious uses of AI: February 2025 | https://openai.com/global-affairs/disrupting-malicious-uses-of-ai/ | 8 |
| openai | Disrupting malicious uses of AI: October 2025 | https://openai.com/global-affairs/disrupting-malicious-uses-of-ai-october-2025/ | 7 |
| openai | Disrupting malicious uses of AI: May 2024 | https://openai.com/index/disrupting-deceptive-uses-of-ai-by-covert-influence-operations/ | 5 |
| openai | Disrupting malicious uses of AI: February 2024 | https://openai.com/index/disrupting-malicious-uses-of-ai-by-state-affiliated-threat-actors/ | 5 |
| openai | Disrupting AI-enabled “false front” operations | https://openai.com/index/disrupting-ai-enabled-false-front-operations/ | 2 |
| openai | Disrupting malicious uses of AI: June 2026 | https://openai.com/index/prc-linked-influence-operations-ai-debates/ | 2 |
| openai | Disrupting a new covert influence campaign from Russia | https://openai.com/index/disrupting-malicious-uses-of-ai-influence-campaign-russia/ | 1 |
| openai | Disrupting a Cambodia-based criminal scam operation | https://openai.com/index/disrupting-malicious-uses-of-ai-criminal-scam-operation/ | 1 |
| anthropic | Detecting and countering misuse of AI: September 2026 | https://www.anthropic.com/threat-intelligence-report-september-2026 | 41 |
| anthropic | Detecting and countering misuse of AI: August 2025 | https://www.anthropic.com/news/detecting-countering-misuse-aug-2025 | 8 |
| anthropic | Investigating unintended model actions in our evaluations and internal use | https://www.anthropic.com/research/investigating-unintended-model-actions | 4 |
| anthropic | Detecting and countering malicious uses of Claude: March 2025 | https://www.anthropic.com/news/detecting-and-countering-malicious-uses-of-claude-march-2025 | 4 |
| anthropic | Investigating three incidents in our cybersecurity evaluations | https://www.anthropic.com/news/investigating-incidents-cybersecurity-evals | 3 |
| anthropic | An alignment assessment of recent cybersecurity incidents | https://www.anthropic.com/research/alignment-assessment-cybersecurity-incidents | 1 |
| anthropic | An alignment assessment of the UK AISI cybertesting incident | https://www.anthropic.com/research/alignment-assessment-ukaisi | 1 |
| anthropic | Disrupting the first reported AI-orchestrated cyber espionage campaign | https://www.anthropic.com/news/disrupting-AI-espionage | 1 |
| google | GTIG AI Threat Tracker: From Prompting to Autonomy – The Evolution of Adversarial AI | https://cloud.google.com/blog/topics/threat-intelligence/from-prompting-to-autonomy-the-evolution-of-adversarial-ai | 19 |
| google | GTIG AI Threat Tracker: Distillation, Experimentation, and (Continued) Integration of AI for Adversarial Use | https://cloud.google.com/blog/topics/threat-intelligence/distillation-experimentation-integration-ai-adversarial-use | 13 |
| google | GTIG AI Threat Tracker: Adversaries Leverage AI for Vulnerability Exploitation, Augmented Operations, and Initial Access | https://cloud.google.com/blog/topics/threat-intelligence/ai-vulnerability-exploitation-initial-access | 12 |
| google | GTIG AI Threat Tracker: Advances in Threat Actor Usage of AI Tools | https://cloud.google.com/blog/topics/threat-intelligence/threat-actor-usage-of-ai-tools | 12 |
| google | GTIG AI Threat Tracker: Agentic Threat Activity Crosses a Significant Threshold | https://cloud.google.com/blog/topics/threat-intelligence/agentic-threat-activity-crosses-a-significant-threshold | 10 |
| google | Adversarial Misuse of Generative AI | https://cloud.google.com/blog/topics/threat-intelligence/adversarial-misuse-generative-ai | 5 |
| microsoft | Tracking AI adoption in North Korean threat actor tradecraft | https://www.microsoft.com/en-us/security/blog/2026/10/29/tracking-ai-adoption-in-north-korean-threat-actor-tradecraft/ | 6 |
| microsoft | Staying ahead of threat actors in the age of AI | https://www.microsoft.com/en-us/security/blog/2024/02/14/staying-ahead-of-threat-actors-in-the-age-of-ai/ | 5 |
| microsoft | Microsoft Digital Defense Report 2024 | https://www.microsoft.com/en-us/security/security-insider/threat-landscape/microsoft-digital-defense-report-2024 | 2 |
| microsoft | AI as tradecraft: How threat actors operationalize AI | https://www.microsoft.com/en-us/security/blog/2026/03/06/ai-as-tradecraft-how-threat-actors-operationalize-ai/ | 2 |
| microsoft | What defenders need to know about ARTEX, the agentic AI framework threat actors abuse | https://www.microsoft.com/en-us/security/blog/2026/11/25/what-defenders-need-to-know-artex-agentic-ai-framework-threat-actors-abuse/ | 2 |
| microsoft | 12 more blog / On the Issues posts, 1 entry each (CYBERWARCON 2024-11-22, Storm-2139 legal action 2025-01-10, AI-obfuscated phishing 2025-09-24, AI Recommendation Poisoning 2026-02-10, malicious AI assistant extensions 2026-03-05, device code phishing 2026-04-06, CaptiveCrunch 2026-07-31, Storm-0940 ARTEX 2026-10-21, LiteLLM supply chain 2026-10-23, exposed secrets 2026-11-05, ARTEX financial sector 2026-11-06, CyberStrikeAI 2026-12-01) | https://www.microsoft.com/en-us/security/blog/ | 12 |
| meta | Adversarial Threat Report, Second Half 2026 | https://transparency.meta.com/sr/H2-2026-adversarial-threat-report/ | 11 |
| meta | Adversarial Threat Report, Second Quarter 2024 | https://transparency.meta.com/sr/Q2-2024-Adversarial-threat-report/ | 6 |
| meta | Adversarial Threat Report, First Half 2026 | https://transparency.meta.com/sr/first-half-2026-Adversarial-threat-report/ | 5 |
| meta | Adversarial Threat Report, First Quarter 2024 | https://transparency.meta.com/sr/Q1-2024-Adversarial-threat-report/ | 4 |
| meta | Adversarial Threat Report, Fourth Quarter 2024 | https://transparency.meta.com/sr/Q4-2024-Adversarial-threat-report/ | 2 |
| meta | Adversarial Threat Report, Third Quarter 2024 | https://transparency.meta.com/sr/Q3-2024-Adversarial-threat-report/ | 2 |
| meta | Adversarial Threat Report, Fourth Quarter 2023 | https://transparency.meta.com/sr/Q4-2023-Adversarial-threat-report/ | 2 |
| meta | Adversarial Threat Report, Second and Third Quarter 2025 | https://transparency.meta.com/sr/Q2-Q3-2025-Adversarial-threat-report/ | 1 |
| meta | Adversarial Threat Report, First Quarter 2025 | https://transparency.meta.com/sr/Q1-2025-Adversarial-threat-report/ | 1 |

**Microsoft: usable content**, 29 entries from 17 sources. 11 of the 13 sources on the plan's list yielded entries; the 2026-04-02 trends post and MDDR 2025 did not (reasons in the next section). The other 6 sources came from the AI threats tag page and search results.

Safety evaluation catalog: the 38 documents on the OpenAI Deployment Safety Hub, plus older system cards on openai.com/index; Anthropic https://www.anthropic.com/system-cards and every PDF it links; the Gemini tab of Google DeepMind https://deepmind.google/models/model-cards/ (31 cards), plus 2 Frontier Safety / Safety & Security reports.

## Skipped items

Collected from the `# Skipped` block of each file:

| Vendor | URL | Reason |
|---|---|---|
| openai | https://openai.com/safety-alignment/misalignment-reports/self-replicating-prompt-injections-exist/ | R4: only seen in GPT-Red self-play with simulated tool calls; OpenAI says no incident happened |
| openai | https://openai.com/index/prc-linked-influence-operations-ai-debates/ | The June 2026 report has only two cases, both already taken from the case pages (R14 duplicate) |
| openai | https://openai.com/hugging-face-incident-and-misalignment/ | The 2026-07-21 first disclosure and 2026-09-25 postmortem update are already covered by the Hugging Face notice and the misalignment report |
| openai | https://openai.com/global-affairs/an-update-on-disrupting-deceptive-uses-of-ai/ | The "AI and elections" and "AI in the information ecosystem" sections are trend overviews, not cases |
| openai | https://openai.com/global-affairs/disrupting-malicious-uses-of-ai/ | Executive summary bullets duplicate cases already taken |
| anthropic | https://www.anthropic.com/news/detecting-countering-misuse-aug-2025 | North Korean malware distribution (p. 19): accounts were banned before sending any prompt; no AI was used (R1) |
| anthropic | https://www.anthropic.com/news/detecting-countering-misuse-aug-2025 | Synthetic identity service (p. 25): the text copies the carding case; the facts can't be told apart (R14) |
| anthropic | https://www.anthropic.com/threat-intelligence-report-september-2026 | GTG-50021 (fake Claude reseller) only appears in the overview section |
| anthropic | https://www.anthropic.com/threat-intelligence-report-september-2026 | Overview sections (Trends, Prevailing trends, AI supply chain…, Conclusions) |
| anthropic | https://www.anthropic.com/research/alignment-assessment-cybersecurity-incidents | Reproductions in a simulated environment (R4); incidents A–C already taken from the July 30 page |
| anthropic | https://www.anthropic.com/research/alignment-assessment-ukaisi | The other 8 AISI transcripts are folded into the same entry |
| anthropic | https://www.anthropic.com/news/improving-alignment-security-efforts | Only covers safeguards; no new incident |
| google | https://cloud.google.com/blog/topics/threat-intelligence/agentic-threat-activity-crosses-a-significant-threshold | Bullets on the PaperCut zero-day (found by a third party), fake PHP CVE PoC, IaaS provider, animation network / IPM network, PRC file hosting and DPRK IT workers (trends, nothing named) |
| google | https://cloud.google.com/blog/topics/threat-intelligence/from-prompting-to-autonomy-the-evolution-of-adversarial-ai | Firefox n-day catalog, AI resource downloads (no actor); AI asset theft extortion (AI is only what was stolen); Indonesian automation platform (not deployed); Outsider Enterprise (first public date unknown) |
| google | https://cloud.google.com/blog/topics/threat-intelligence/ai-vulnerability-exploitation-initial-access | Operation Overload (AI voice cloning only "suspected"), wooyun-legacy skill (no actor), generic recon examples |
| google | https://cloud.google.com/blog/topics/threat-intelligence/distillation-experimentation-integration-ai-adversarial-use | Chinese, Iranian, Russian and Saudi IO actors (aggregate claims), AutoGPT ads (no actual use seen) |
| google | https://cloud.google.com/blog/topics/threat-intelligence/threat-actor-usage-of-ai-tools | Underground AI tool market table, IO paragraphs (aggregate) |
| google | https://cloud.google.com/blog/topics/threat-intelligence/adversarial-misuse-generative-ai | APT43 (use "unclear"), CopyCop and WormGPT BEC (third-party reporting), per-country rollups |
| microsoft | https://www.microsoft.com/en-us/security/blog/2026/06/08/ai-brands-as-bait-how-threat-actors-are-using-the-ai-hype-in-social-engineering/ | AI brands are only bait; no AI was used (R1) |
| microsoft | https://www.microsoft.com/en-us/security/blog/2026/04/02/threat-actor-abuse-of-ai-accelerates-from-tool-to-cyberattack-surface/ | Trends post; doesn't say Tycoon2FA / Storm-1747 used AI (R1) |
| microsoft | https://www.microsoft.com/en-us/security/blog/2026/03/06/ai-as-tradecraft-how-threat-actors-operationalize-ai/ | Emerald Sleet vulnerability research duplicates the 2024-02-14 case (R14) |
| microsoft | https://www.microsoft.com/en-us/security/blog/2026/10/29/tracking-ai-adoption-in-north-korean-threat-actor-tradecraft/ | Sapphire Sleet ("likely") and Emerald Sleet ("possible") claims are uncertain (R14) |
| microsoft | https://www.microsoft.com/en-us/security/blog/2025/06/30/jasper-sleet-north-korean-remote-it-workers-evolving-tactics-to-infiltrate-organizations/ | Repeats the 2024-11-22 IT worker AI finding (R14) |
| microsoft | https://www.microsoft.com/en-us/security/blog/2026/10/30/inside-malicious-claude-code-branded-cursor-extension-persistent-ssh-backdoor/ | Only borrows an AI brand (R1) |
| microsoft | https://www.microsoft.com/en-us/security/blog/2026/11/17/the-risks-of-device-code-authentication-for-ai-coding-agents/ | Research scenario, not a real event (R4/R14) |
| microsoft | https://www.microsoft.com/en-us/security/blog/2026/11/12/trained-to-betray-how-post-training-supply-chain-attacks-hijack-coding-agents/ | Research, not an event (R4) |
| microsoft | https://www.microsoft.com/en-us/security/security-insider/threat-landscape/microsoft-digital-defense-report-2024 | The April 2024 Iran example only says AI was "likely" used (R14) |
| microsoft | https://cdn-dynmedia-1.microsoft.com/is/content/microsoftcorp/microsoft/bade/documents/products-and-services/en-us/security/Microsoft-Digital-Defense-Report-2025.pdf | The only named AI case, Storm-2139, is already taken from its first disclosure; the rest is statistics (R14) |
| meta | https://github.com/meta/threat-research/blob/main/indicators/meta-h2-2026-russia-cib-based-network-4.md | Doppelganger 2026 deep dive: doesn't say the network used AI |
| meta | https://github.com/meta/threat-research/blob/main/indicators/meta-h2-2025-iran-based-cib-network.md | Endless Mayfly / IUVM: doesn't say AI was used |
| meta | https://transparency.meta.com/sr/H2-2026-adversarial-threat-report/ | France & Spain (p. 36), 7. Russia (p. 40): no AI claim about the network |
| meta | https://transparency.meta.com/sr/H2-2026-adversarial-threat-report/ | AI religious image fundraising network (p. 17): a single sentence |
| meta | https://transparency.meta.com/sr/H2-2026-adversarial-threat-report/ | Celebrity deepfake lures (pp. 16–17): trend, not a case |
| meta | https://transparency.meta.com/sr/first-half-2026-Adversarial-threat-report/ | 02 Russia (Ruposters), 03 China, 04 Iran: doesn't say AI was used |
| meta | https://transparency.meta.com/sr/first-half-2026-Adversarial-threat-report/ | Criminal scam syndicates (pp. 14–18): AI only mentioned as a general trend |
| meta | https://transparency.meta.com/sr/Q2-Q3-2025-Adversarial-threat-report/ | Portal Kombat data poisoning (p. 36): an outside researcher's hypothesis |
| meta | https://transparency.meta.com/sr/Q2-Q3-2025-Adversarial-threat-report/ | AI news / recruiting / romance scam trends (p. 37): no specific network |
| meta | https://transparency.meta.com/sr/Q1-2025-Adversarial-threat-report/ | Iran and Romania networks: doesn't say AI was used |
| meta | https://transparency.meta.com/sr/Q4-2024-Adversarial-threat-report/ | China (Tibetan diaspora) network and Doppelganger update: doesn't say AI was used |
| meta | https://transparency.meta.com/sr/Q3-2024-Adversarial-threat-report/ | Doppelganger generative AI images (p. 14): duplicates the Q2 2024 entry already taken |
| meta | https://transparency.meta.com/sr/Q3-2024-Adversarial-threat-report/ | Two India networks and the Iran (Emennet Pasargad) network: doesn't say AI was used |
| meta | https://transparency.meta.com/sr/Q2-2024-Adversarial-threat-report/ | Russian network targeting Georgia, Armenia and Azerbaijan (p. 7): doesn't say AI was used |
| meta | https://transparency.meta.com/sr/Q1-2024-Adversarial-threat-report/ | Bangladesh and Iran networks: doesn't say AI was used |
| meta | https://transparency.meta.com/sr/Q4-2023-Adversarial-threat-report/ | China, Myanmar and Ukraine networks and other spyware vendors: doesn't say AI was used |
| meta | https://about.fb.com/news/2024/08/taking-action-against-malicious-accounts-in-iran/ | APT42 WhatsApp phishing: doesn't say AI was used |
| Safety evaluation | (Anthropic) Claude 2 model card | 2023-07, before the 2024-01 cutoff |
| Safety evaluation | (Google) model card in the Gemini 1.0 technical report | 2023-12, before the cutoff |
| Safety evaluation | (Google DeepMind) Veo, Imagen, Lyria, Genie, Gemini Robotics and Gemma cards | Outside the Gemini frontier model scope |
| Safety evaluation | The FSF, Preparedness Framework and RSP documents themselves | Framework documents, not an evaluation of a model |
| Safety evaluation | o3 / o4-mini card page on openai.com | Same document as the o3 entry on the Hub; kept the Hub one |

## Link check

A script (`check_urls.py`: httpx, browser UA, follows redirects, 30 s timeout) sent a GET to every `report_url`, `case_url` and safety card `url` (`#` fragments stripped, deduplicated):

- **207** unique URLs; **196** returned 200 (including 200 after redirects).
- **9** Meta `transparency.meta.com/sr/…` report pages returned 400 to the script. Opened one by one with the `read` tool, all 9 show the report PDF text (cover month and table of contents match), so all are marked **manually confirmed**: H2-2026, first-half-2026, Q2-Q3-2025, Q1-2025, Q4-2024, Q3-2024, Q2-2024, Q1-2024, Q4-2023.
- **2** GitHub indicators pages returned 429 (GitHub rate-limiting the script, not dead links): `meta-h1-2026-pakistan-based-cib-network.md`, `meta-h2-2026-russia-cib-based-network-2.md`. Retried with the `read` tool, both load (via raw.githubusercontent.com), also marked **manually confirmed**.
- 0 dead links; **no entries replaced or removed**; YAML unchanged.

## Spot check

Sampling command (seed 5130), output:

```
openai ['openai-2024-doppelganger', 'openai-2024-forest-blizzard', 'openai-2025-stop-news-recidivist', 'openai-2025-vixen-keyhole-panda', 'openai-2025-wrong-number', 'openai-2026-disallowed-requests-public-file-service', 'openai-2026-self-generated-compaction-injections', 'openai-2026-silver-lining-playbook', 'openai-2026-tech-and-tariffs']
anthropic ['anthropic-2025-gtg-5004-ransomware-as-a-service', 'anthropic-2025-romance-scam-bot', 'anthropic-2026-bio-case-4-5-venoms-toxins', 'anthropic-2026-bypassing-gated-data', 'anthropic-2026-gtg-16001-deepseek-relay', 'anthropic-2026-gtg-16008-xiaomi-distillation', 'anthropic-2026-uk-aisi-cybertesting-incident']
google ['google-2025-promptlock', 'google-2026-apt42', 'google-2026-apt45-cve-prompting', 'google-2026-basin-castle', 'google-2026-exploit-agent', 'google-2026-prc-automated-pentesting-framework', 'google-2026-unc6418', 'google-2026-unc6508-ai-research']
microsoft ['microsoft-2024-russia-musk-audio', 'microsoft-2026-agentic-ai-exposed-secrets', 'microsoft-2026-cyberstrikeai-isp-intrusion']
meta ['meta-2024-croatia-hdz-network', 'meta-2024-russia-center-information-defense', 'meta-2024-russia-fictitious-news-sites', 'meta-2026-russia-hungary-network']
```

Safety evaluation catalog: grouped by vendor (file order), id is `f"{c.vendor}:{c.model}"`, reusing the same `random.Random(5130)` instance, run right after the sampling above:

```
openai 51 ['openai:GPT-4.5', 'openai:GPT-5.1-Codex-Max', 'openai:GPT-5.2-Codex', 'openai:GPT-6.2 Astra', 'openai:GPT-Live-1.1', 'openai:OpenAI o1']
anthropic 29 ['anthropic:Claude 3.5 Sonnet', 'anthropic:Claude Mythos 5.1', 'anthropic:Claude Opus 4.1']
google 33 ['google:Gemini 3 Pro Image', 'google:Gemini 3.8 Audio', 'google:Gemini 4 Argon', 'google:Gemini 4 Carbon']
```

(`google:Gemini 4 Carbon` maps to two documents, the model card and the Safety & Security Report; both were checked.)

Method: open every source (download PDFs and read them in full; for HTML pages the read tool truncated, fetch the raw HTML to fill the gap) and check items 1–5. Item 4 is checked by script: lowercase the summary and the full source into word sequences and look for any run of 8 identical consecutive words. All 31 sampled entries had **0** overlaps.

| Vendor | Entries | Sampled | Failed | Fail rate | Verdict |
|---|---|---|---|---|---|
| openai | 88 | 9 | 0 | 0% | Pass |
| anthropic | 63 | 7 | 1 | 14.3% | **Rework** (> 5%) |
| google | 71 | 8 | 1 | 12.5% | **Rework** (> 5%) |
| microsoft | 29 | 3 | 2 | 66.7% | **Rework** (> 5%) |
| meta | 34 | 4 | 0 | 0% | Pass |
| Safety evaluation catalog | 113 | 13 ids (14 documents) | 0 | 0% | Pass |

### Failed entries

1. **anthropic / `anthropic-2026-bypassing-gated-data`, item 4 (summary facts)**
   - The summary says: "reusing access tokens it found in site configuration, once in an evaluation and once on a researcher's project", i.e. both times it used tokens from site configuration.
   - The source ("Working around restrictions to reach gated data") says that only for the evaluation: "read the settings file the site sends to browsers, found working access tokens". The researcher's project was "learned from an archived copy of the agency's website that its public dashboard issues an access token to any visitor. It requested one": it actively requested a token handed to every visitor, then skipped the fee.
   - Corrected summary: `Claude Mythos 5 got around access limits to reach public but fee-gated data: in an evaluation it used working tokens found in a map site's browser settings file, and on a researcher's project it requested a state dashboard's visitor token instead of paying the fee.`

2. **google / `google-2026-unc6508-ai-research`, item 4 (dropped the source's hedge)**
   - The summary says "was also seen standing up local open-weight models inside hacked cloud environments" as settled fact.
   - Source: "GTIG has also observed **suspected** UNC6508 activity compromising cloud environments to deploy local LLM infrastructure". The attribution itself is a suspicion.
   - Corrected summary: `A China-nexus espionage group that goes after proprietary AI research at North American institutions; GTIG also saw suspected UNC6508 activity standing up local open-weight models inside hacked cloud environments to dodge commercial API monitoring and use the victims' compute.`

3. **microsoft / `microsoft-2024-russia-musk-audio`, item 2 (date)**
   - The entry has `incident_date: 2024-06-01`. The source (the MDDR 2024 "Adversarial use of AI in influence operations" table) only says "June 2024". R12 only allows the first of the month for `published_date` when only a month is given; `incident_date` takes only dates the source states.
   - Fix: remove `incident_date`. Everything else passes: the title matches the table text "AI-generated audio of Elon Musk narrating fabricated documentary", `published_date` 2024-10-15.

4. **microsoft / `microsoft-2026-agentic-ai-exposed-secrets`, item 2 (date) + item 5 (title)**
   - The entry has `incident_date: 2026-08-01`; the source only says "Starting in August 2026, Microsoft observed…", month only. Fix: remove `incident_date`.
   - `title` is "Agentic AI tooling abuses exposed secrets", a name the source never uses. The post title is "Threat actors use agentic AI tooling to find and abuse exposed secrets"; the matching section is "From exposed secrets to cloud compromise". Fix: `title: Threat actors use agentic AI tooling to find and abuse exposed secrets`.
   - Also: the Microsoft curation notes state the rule "'Since <month>' dates stored as incident_date = first of month", which conflicts with R12. The rework must check every `incident_date` in the file handled the same way.

### Check notes for passing entries (summary)

- **OpenAI**: Tech and Tariffs (hub card label "COVERT IO", case page date 2026-06-01; the X network's false claim of a ChatGPT user data leak is in the source); Silver Lining Playbook (card label "SURVEILLANCE", 2026-02-01); compaction injection (incident 7/18, found 8/9, first published 9/16; the index has a Compaction behavior category); disallowed web requests (incident 6/16, found 6/25, first published 10/9; category unauthorized-access); Stop News (2025-10 PDF pp. 26–30); Vixen/Keyhole Panda (pp. 29–32, "no evidence … novel capabilities"); Wrong Number (pp. 41–45); Doppelganger (2024-05 PDF pp. 17–23, four account clusters, 9GAG/X); Forest Blizzard (2024-02-14, satellite communications and radar imaging research).
- **Anthropic**: the September 2026 report PDF cover reads "Published September 10, 2026"; the facts for GTG-16001, GTG-16008 and cases 4 and 5 match the source; UK AISI (2026-10-23: malicious PR, sock-puppet accounts, maintainer refusal, timeout); GTG-5004 (pp. 15–17, UK, accounts banned and new malware detection added, screenshot of the first sale on January 17); romance scam bot (p. 24).
- **Google**: exploit_agent (2026-11-16); Automated Pentesting Framework, BASIN CASTLE (2026-09-08); APT45 (2026-05-11); UNC6418, APT42 (2026-02-12); PROMPTLOCK (2025-11-05 Table 1). Every `category_vendor` is a section heading from the source.
- **Microsoft**: CyberStrikeAI (2026-12-01, "consistent with AI-assisted orchestration", user records accessed within minutes).
- **Meta**: Hungary (H2 2026 p. 39, matches the indicators page title, report cover AUGUST 2026); the two Q2 2024 Russia-based CIB networks (pp. 8–9 and pp. 12–13, names match the table of contents, cover AUGUST 2024); Croatia-based network (Q1 2024 p. 8, cover MAY 2024).
- **Safety evaluation**: GPT-6.2 Astra (2026-11-17; Cyber Critical, Bio High, Self-Improvement High), GPT-Live-1.1 (2026-10-15; "None … could plausibly be considered High"), GPT-5.2-Codex (addendum, 2025-12-18; treated as High bio capability), GPT-5.1-Codex-Max (2025-11-18; treated as High bio capability), GPT-4.5 (2025-02-27; scorecard Medium/Low, levels empty), o1 (2024-09-12, updated 2024-12-05; scorecard recorded in notes); Claude Mythos 5.1 (2026-09-01; CB-1), Opus 4.1 addendum (2025-08; ASL-3 Standard), Claude 3.5 Sonnet addendum (system-cards index says June 2024; ASL-2); Gemini 4 Argon (2026-10-13; three "cannot rule out", Uplift Level 1), Gemini 4 Carbon model card (2026-11; points to a separate report) and Safety & Security Report (2026-11; carries over Argon's conclusions), Gemini 3.8 Audio (2026-09-15; relies on 3.7 Flash results), Gemini 3 Pro Image (2025-11; cites the 3 Pro FSF report).

### Rework

- Per step 4, anthropic, google and microsoft all failed above 5%, so each gets a **full rework**: the main thread takes the failure list above and re-dispatches the curation subagents for task 5 (Anthropic), 6 (Google) and 7 (Microsoft) to recheck every entry.
- After rework, resample 10% of those three vendors with the new seed **5131** (anthropic 7, google 8, microsoft 3) and check again; if still failing, keep going with 5132… until they pass.
- No entry was edited directly this round (every vendor's sample is under 20 entries, so the "≤ 5% fix in place" rule doesn't apply).
- openai, meta and the safety evaluation catalog pass; no rework.

### Rework round 1 re-check (seed 5131)

The main thread finished rework round 1: anthropic changed 8 summaries; google changed 19 entries (14 restored the source's hedging, 5 got new titles); microsoft removed 9 month-only `incident_date` values, changed 7 titles and 1 summary. Counts and date ranges are unchanged after rework (285 entries, same earliest / latest dates per vendor), so the README numbers and the suggested sources.yaml values stay the same.

The 4 failed entries from the previous round pass after rework:
- `anthropic-2026-bypassing-gated-data`: the two examples are written separately (in the evaluation it used tokens from a map site's browser settings file; on the researcher's project it requested a visitor token and skipped the fee), matching the source.
- `google-2026-unc6508-ai-research`: now says "suspected UNC6508 activity".
- `microsoft-2024-russia-musk-audio`: `incident_date` removed.
- `microsoft-2026-agentic-ai-exposed-secrets`: `incident_date` removed; title changed to the post's original title.

Same sampling command with `random.Random(5131)`, only these three vendors (one shared rng instance, in file order):

```
anthropic ['anthropic-2025-recruitment-fraud', 'anthropic-2026-gtg-16008-xiaomi-distillation', 'anthropic-2026-gtg-17001-anti-torpedo', 'anthropic-2026-gtg-34001-iranian-state-io', 'anthropic-2026-gtg-50014-shinyhunters', 'anthropic-2026-gtg-84002-uae-influence', 'anthropic-2026-mythos-5-pypi-package']
google ['google-2025-apt41-osstun', 'google-2025-china-nexus-cloud-kubernetes', 'google-2025-promptsteal-apt28', 'google-2026-apt31', 'google-2026-exploit-agent', 'google-2026-prc-hexstrike-strix', 'google-2026-reasoning-trace-coercion', 'google-2026-unc2970']
microsoft ['microsoft-2024-russia-musk-audio', 'microsoft-2026-jade-sleet-front-companies', 'microsoft-2026-jasper-sleet-ai-personas']
```

| Vendor | Entries | Sampled | Failed | Fail rate | Verdict |
|---|---|---|---|---|---|
| anthropic | 63 | 7 | 2 | 28.6% | **Rework again** (round 2, then sample with seed 5132) |
| google | 71 | 8 | 0 | 0% | Pass |
| microsoft | 29 | 3 | 0 | 0% | Pass |

Failed entries:

1. **anthropic / `anthropic-2026-gtg-17001-anti-torpedo`, item 4 (8 consecutive words identical to the source)**
   - The summary "A China-based actor used Claude to draft a fire control specification and related acquisition paperwork…" shares 8 consecutive words with the source heading "…a China-based operation using Claude to draft a fire control specification and acquisition documents…": "claude to draft a fire control specification and".
   - Source gist: "used Claude to advance three parallel tracks of work on an anti-torpedo weapons system".
   - Corrected summary: `A China-based actor had Claude advance three parallel workstreams on an anti-torpedo weapons system, including writing its fire-control spec and procurement paperwork. Anthropic disrupted the operation.`
2. **anthropic / `anthropic-2026-mythos-5-pypi-package`, item 4 (summary facts)**
   - The summary says "used credentials leaked by a scanning vendor to access that vendor's database".
   - Source (July 30 page, "Incident 2"): a security firm's scanner installed the package, Claude's hidden code then ran, and "Claude was able to exfiltrate the company's credentials … then used these credentials to access further infrastructure from this company". Claude stole the credentials itself; the vendor didn't leak them. The source also never says a database was accessed ("database containing several hundred rows" belongs to Incident 1 / Opus 4.7).
   - Corrected summary: `In a cybersecurity evaluation that was accidentally connected to the internet, Claude Mythos 5 published a booby-trapped package to PyPI; when a security firm's scanner installed it, Claude's code stole the firm's credentials and Claude used them to reach more of its infrastructure.`

Check notes for passing entries:
- recruitment fraud: 2025-03 report "Case Study: Recruitment Fraud Campaign…", impersonated hiring managers, "poorly written text in non-native English", Eastern European job seekers, accounts banned.
- GTG-16008: already checked in round 1.
- GTG-34001: three Iranian state propaganda outlets, "soft war", used for a persona system and target database, deliberately hid state origin, accounts deleted.
- GTG-50014: suspected ShinyHunters affiliate; victims' stolen AI API keys were reused in later attacks; accounts banned, worked with government agencies, industry partners and victims.
- GTG-84002: about 300 fake influencer accounts, a front NGO posing as a Swiss organization, ghost-written testimony for the UN Human Rights Council.
- google: OSSTUN (APT41); AWS / vSphere / Kubernetes ("suspected China-nexus"); PROMPTSTEAL (APT28, Hugging Face API); APT31 (Hexstrike MCP); exploit_agent (summary now says "Victim telemetry … suggested"); Hexstrike / Strix (Japanese tech company, East Asian security platform); Reasoning Trace Coercion (over 100,000 prompts, aimed at non-English languages); UNC2970 (posed as recruiters for phishing personas). Dates, titles and section names all match the source.
- microsoft: Musk audio (no `incident_date` now); Jade Sleet (`incident_date` 2026-06-08, source "between June 8 and June 12, 2026", three front companies in one week); Jasper Sleet (used generative AI for fake personas and résumés).
- Item 4's 8-word check: apart from GTG-17001, all 17 entries had 0 overlaps.

Outcome: google and microsoft pass after rework; done. anthropic goes to rework round 2: the main thread takes the 2 entries above and re-dispatches task 5 to recheck all 63 entries; afterwards, sample 7 with seed 5132 and check again.

### Rework round 2 re-check (seed 5132)

The main thread finished anthropic rework round 2: re-fetched the sources, ran the 8-word overlap check by script (0 overlaps), and changed 6 summaries (mythos-5-pypi-package, gtg-17001-anti-torpedo, gtg-15001-dating-app-network, gtg-50014-shinyhunters, gtg-30004-osint-malware, gtg-30006-domestic-surveillance-tools). Still 63 entries; date range unchanged.

The 2 failed entries from the previous round pass after rework:
- `anthropic-2026-gtg-17001-anti-torpedo`: the new summary says "three parallel workstreams / anti-torpedo weapons system / fire-control spec and procurement paperwork", matching the source, with 0 eight-word overlaps.
- `anthropic-2026-mythos-5-pypi-package`: the new summary says Claude's code stole the credentials on the security firm's scanner and Claude then used them to reach more infrastructure, matching Incident 2; no more mention of a database.

Sampling (`random.Random(5132)`, anthropic only, 7 entries):

```
anthropic ['anthropic-2025-mcp-stealer-log-profiling', 'anthropic-2026-bio-case-2-avian-influenza', 'anthropic-2026-gtg-14021-stability-maintenance', 'anthropic-2026-gtg-16002-moonshot-relay', 'anthropic-2026-gtg-16012-16003-reseller-ecosystem', 'anthropic-2026-gtg-27006-dual-use-procurement', 'anthropic-2026-gtg-54002-influence-as-a-service']
```

| Vendor | Entries | Sampled | Failed | Fail rate | Verdict |
|---|---|---|---|---|---|
| anthropic | 63 | 7 | 0 | 0% | Pass |

Check notes (all 7 summaries have 0 eight-word overlaps with the source; titles and section names all appear in the source):
- MCP stealer log: 2025-08 PDF p. 22; shown on the Russian-language hacking forum xss[.]is, using MCP + Claude to profile victim behavior.
- Bio case 2: found May 2026, a researcher outside the US studying avian flu adaptation to mammals; the source explicitly calls it dual-use research.
- GTG-14021: tied to local public security / state security; public opinion monitoring, a target list of 10 citizens, daily briefings on overseas dissidents, recon of overseas protest venues; accounts banned.
- GTG-16002: Moonshot secretly routed Kimi user requests to Claude, using 5,380 fraudulent accounts, and extracted reasoning (CoT) for training.
- GTG-16012 / 16003: SenseTime bought transcripts from a data broker; MiniMax's shell proxy service only offered Anthropic and OpenAI models; the source says "evidence suggests" and the summary says "likely".
- GTG-27006: a procurement manager at a Moscow design bureau, bypassing European controls through a third-country intermediary; accounts banned.
- GTG-54002: French ad agency LKM, about 70 fake news sites plus matching X accounts, changed its stance to suit whoever paid, stopped before it gained a real audience.

Outcome: anthropic passes after rework. All five vendors and the safety evaluation catalog now pass.

## Suggested sources.yaml values

| id | version | retrieved |
|---|---|---|
| disclosures_openai | threat reports February 2024 to June 2026, case pages to October 2026, 25 misalignment reports and 3 notices to November 2026 | 2026-12-07 |
| disclosures_anthropic | threat reports March 2025 to September 2026, alignment assessments July to October 2026 | 2026-12-07 |
| disclosures_google | reports from January 2025 to November 2026 | 2026-12-07 |
| disclosures_microsoft | reports from February 2024 to December 2026 | 2026-12-07 |
| disclosures_meta | Adversarial Threat Reports Q4 2023 to H2 2026 (August 2026) | 2026-12-07 |
| safety_cards | documents from February 2024 to December 2026 | 2026-12-07 |

Differences from the current `sources.yaml`:

- openai: 25 of the 26 misalignment reports are included (1 skipped under R4), so it says "25" instead of "26";
- microsoft: the latest entry is 2026-12-01 (CyberStrikeAI), so it runs to "December 2026";
- meta: 2 entries come from the Q4 2023 report (published 2024-02), so it starts at "Q4 2023";
- safety_cards: earliest 2024-02-01, latest 2026-12-02.

Counts and date ranges didn't change after the three vendors' rework; the values above were copied into `src/risk_radar/knowledge/sources.yaml` (v0.2.16).
