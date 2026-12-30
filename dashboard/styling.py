"""Dark trading-dashboard CSS."""

CSS = """
<style>
.stApp { background: #0b0f17; color: #e5e7eb; }
header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer, [data-testid="stToolbar"] { visibility: hidden; }
.block-container { max-width: 1100px; padding-top: 2rem; }
/* keep the table steady while the fragment refreshes */
[data-stale="true"] { opacity: 1 !important; }

.orb-title { font-size: 1.7rem; font-weight: 800; letter-spacing: .06em; margin-bottom: 1rem; }
.orb-cards { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: .6rem;
             margin-bottom: 1rem; }
.orb-card { background: #121826; border: 1px solid #1f2937; border-radius: 10px;
            padding: .7rem .8rem; }
.orb-label { font-size: .68rem; color: #94a3b8; text-transform: uppercase; letter-spacing: .08em; }
.orb-value { font-size: 1.15rem; font-weight: 700; margin-top: .2rem; font-variant-numeric: tabular-nums; }

.orb-up { color: #22c55e; }
.orb-down { color: #ef4444; }
.orb-muted { color: #94a3b8; }

.orb-wrap { background: #121826; border: 1px solid #1f2937; border-radius: 10px; overflow-x: auto; }
table.orb { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
table.orb th { text-align: left; font-size: .72rem; color: #94a3b8; text-transform: uppercase;
               letter-spacing: .08em; padding: .7rem .9rem; border-bottom: 1px solid #1f2937; }
table.orb td { padding: .65rem .9rem; border-bottom: 1px solid #1a2233; white-space: nowrap; }
table.orb tr:last-child td { border-bottom: none; }
table.orb td.sym { font-weight: 700; }
table.orb td.empty { text-align: center; color: #94a3b8; padding: 2.5rem 1rem; }

.orb-msg { border-radius: 8px; padding: .6rem .9rem; margin-bottom: .6rem; font-size: .88rem; }
.orb-error { background: #2a1215; border: 1px solid #7f1d1d; color: #fecaca; }
.orb-note { background: #111c2e; border: 1px solid #1e3a5f; color: #bfdbfe; }
.orb-foot { font-size: .75rem; color: #64748b; margin-top: .8rem; }

@media (max-width: 800px) { .orb-cards { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 520px) {
  .block-container { padding-left: .6rem; padding-right: .6rem; }
  .orb-title { font-size: 1.2rem; }
  .orb-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  table.orb th, table.orb td { padding: .5rem .35rem; font-size: .7rem; letter-spacing: 0;
                               white-space: normal; }
}
</style>
"""
