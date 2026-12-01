"""Column contract of the frames fed to IncidentAnalytics (produced by the db repositories)."""

from __future__ import annotations

#: incidents frame: one row per active canonical incident.
#: dtypes: incident_id int64, incident_date datetime64[s] (NaT allowed), year Int64, month Int64,
#: mit_risk_domain / mit_risk_subdomain / predicted_domain string (NA allowed),
#: predicted_confidence Float64 (NA allowed).
ANALYTICS_INCIDENT_COLUMNS: tuple[str, ...] = (
    "incident_id",
    "incident_date",
    "year",
    "month",
    "mit_risk_domain",
    "mit_risk_subdomain",
    "predicted_domain",
    "predicted_confidence",
)

#: entities frame: one row per (incident, organization, role) link of active incidents.
#: dtypes: incident_id int64, organization_slug string (canonical slug), display_name string,
#: role string (EntityRole value).
ANALYTICS_ENTITY_COLUMNS: tuple[str, ...] = (
    "incident_id",
    "organization_slug",
    "display_name",
    "role",
)
