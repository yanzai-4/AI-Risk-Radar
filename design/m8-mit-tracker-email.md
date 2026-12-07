# Draft: email to the MIT AI Risk Initiative about the AI Incident Tracker

To: airisk@mit.edu
Subject: Attribution and data access for the AI Incident Tracker in a student project (AI Risk Radar)

Dear MIT AI Risk Initiative team,

We are a student team in CS5130 at <university>, building AI Risk Radar, a free, non-commercial
web app that helps people see which kinds of AI incidents have happened to systems similar to
the one they are building. The app is open source (https://github.com/yanzai-4/cs5130-ai-risk-radar)
and runs at https://riskradar.ryan-yan.site.

What we use from the AI Incident Tracker
- One snapshot of the public incident list behind https://airisk.mit.edu/ai-incident-tracker,
  fetched once on 2026-12-07 from the list endpoint
  (airi-echarts-visualizations.vercel.app/api/data/incidents?chartType=incident-list).
  We store the file locally with its SHA-256 and fetch date and never call the endpoint again
  at run time. We have not used the per-incident detail endpoint.
- Per incident we keep only the highest severity score (1-5), the risk subdomain, the AI system
  name and the snapshot date, joined to the AI Incident Database by incident id. Titles and
  summaries are not stored.

How it appears and how we credit you
- Incident pages show a "Highest severity (MIT AI Incident Tracker)" badge, labelled as an LLM
  classification. Lists of similar incidents show the same score. The score is reference
  information only; it is not used in our risk ranking or in any LLM prompt.
- Every response and page that shows it carries this attribution, and our /sources page lists
  it with a link to the tracker:
  "Harm severity from the MIT AI Incident Tracker (MIT AI Risk Initiative; LLM classification by
  Arcola AI), licensed CC BY 4.0."
- We also use the MIT AI Risk Repository taxonomies and the MIT AI Risk Mitigation Repository,
  credited the same way.

Our questions
1. Is this use and attribution acceptable to you? Would you like the wording changed (for
   example, to name the Arcola AI classification differently or to cite a paper)?
2. Is there an official, versioned export of the tracker data (CSV/JSON, with a licence and a
   version or date) that we should use instead of the dashboard endpoint? If there is one, we
   will switch to it in our next data update.
3. Is CC BY 4.0 the right licence for the tracker data, as stated in the airisk.mit.edu footer?

If you would prefer that we stop using the data, please tell us and we will remove it.

Thank you for making this work public.

Best regards,
<names>
<course, university, contact email>
