"""SysAgent – Oberfläche für die Demo.

Start lokal:            streamlit run app.py
Mit Demo-API (nur erfundene Test-Tickets):   ALLOW_REMOTE=1 streamlit run app.py
"""
from __future__ import annotations

import json
import os
import socket
from urllib.parse import urlparse

import streamlit as st

from agent import audit, config, guard, providers
from agent.llm import LLMError, make_llm
from agent.pipeline import Agent
from compare import je_1000
from eval import _pct, datenort, kosten_text

st.set_page_config(page_title="SysAgent – Prototyp für SysTec", page_icon="🛠️", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.6rem;}
.badge {display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;margin-right:6px}
.b-ok{background:#e3f4e8;color:#11703a}.b-info{background:#e7eefb;color:#1f4fa8}
.b-warn{background:#fff1d1;color:#8a5a00}.b-block{background:#fde3e1;color:#b3261e}.b-skip{background:#eef0f3;color:#5b6573}
.status{display:block;padding:7px 11px;border-radius:8px;font-size:13px;font-weight:600;margin:4px 0}
.s-lokal{background:#e3f4e8;color:#11703a}.s-demo{background:#fff1d1;color:#8a5a00}
.s-aus{background:#eef0f3;color:#6b7480;font-weight:500}.s-mock{background:#eef0f3;color:#5b6573}
.ticket{border:1px solid #e3e7ee;border-radius:10px;padding:14px 16px;background:#fbfcfe}
.small{color:#5b6573;font-size:13px}
.foot{color:#8a93a1;font-size:12px;margin-top:28px}
</style>""", unsafe_allow_html=True)

BADGE = {"ok": ("OK", "b-ok"), "info": ("INFO", "b-info"), "warn": ("PRÜFEN", "b-warn"),
         "block": ("GESTOPPT", "b-block"), "skip": ("–", "b-skip")}
ROUTE_LABEL = {"regel": "Standardfall per Regel – ohne KI", "quarantaene": "Quarantäne – manuelle Prüfung",
               "manuell": "Manuell – Versand blockiert (Egress-Prüfung)"}

# Auswählbare Anbieter. STACKIT ist vorbereitet, aber ohne Zugang – nur als Hinweis sichtbar, nicht wählbar.
ANBIETER = {"local": "Lokal (Ollama)", "openrouter": "Demo: OpenRouter (gpt-oss-20b)", "mock": "Mock (nur Test, keine KI)"}
STATUS = {"local": ("s-lokal", "Lokal – nichts verlässt den Rechner"),
          "openrouter": ("s-demo", "Demo: OpenRouter – nur synthetische, maskierte Daten"),
          "mock": ("s-mock", "MOCK – Schlüsselwort-Attrappe, keine KI")}
PRODUKTIV = "Produktiv: STACKIT eu01 / SysTec-RZ – Zugang ausstehend"


def internet_verbunden() -> bool:
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=0.6).close()
        return True
    except OSError:
        return False


@st.cache_resource
def get_agent(backend: str, model: str | None) -> Agent:
    return Agent(make_llm(backend, model))


@st.cache_data(ttl=60, show_spinner=False)
def remote_verfuegbar(backend: str, model: str | None) -> tuple[bool, str]:
    """Remote: Modell-Liste nicht bei jedem Klick neu abfragen."""
    return get_agent(backend, model).llm.available()


@st.cache_data
def load_tickets() -> list[dict]:
    return json.loads((config.DATA_DIR / "tickets.json").read_text(encoding="utf-8"))


def remote_sperre(profil: providers.Profile | None) -> str:
    """Grund, warum ein Remote-Profil gesperrt ist ("" = frei). Einmal je Sitzung ins Audit-Log."""
    if profil is None or not profil.remote:
        return ""
    d = guard.check_remote(profil.host, urlparse(profil.base_url).scheme)
    if d.erlaubt:
        return ""
    if not st.session_state.get(f"gesperrt-{profil.name}"):
        st.session_state[f"gesperrt-{profil.name}"] = True
        audit.write("-", "Remote-Freigabe", "blockiert", {"grund": d.grund, "quelle": "Oberfläche"},
                    kontext={"provider": profil.name, "region": profil.region, "remote": True, "egress_check": "n/a"})
    return d.grund


for key, start in (("results", {}), ("ki_aufrufe", 0), ("extern_aufrufe", 0)):
    st.session_state.setdefault(key, start)

# ---------------- Seitenleiste: Betriebsstatus ----------------
with st.sidebar:
    st.subheader("Betriebsstatus")
    start = config.PROVIDER if config.PROVIDER in ANBIETER else "local"
    backend = st.selectbox("Modell-Anbieter", list(ANBIETER), index=list(ANBIETER).index(start),
                           format_func=ANBIETER.get)
    klasse, text = STATUS[backend]
    st.markdown(f'<span class="status {klasse}">{text}</span>'
                f'<span class="status s-aus">{PRODUKTIV}</span>', unsafe_allow_html=True)

    profil = providers.get(backend) if backend != "mock" else None
    remote = bool(profil and profil.remote)
    vorgabe = (os.environ.get("AGENT_MODEL") if backend == "local" else None) or (profil.model if profil else "–")
    model = st.text_input("Modell", vorgabe, disabled=backend != "local")
    modell_arg = model if backend == "local" else None  # Remote: Modell fest aus dem Profil
    agent, ok, msg = None, False, ""
    sperre = remote_sperre(profil)
    if sperre:
        st.error(f"{sperre}.\n\nDemo-Modus starten mit:\n\n`ALLOW_REMOTE=1 streamlit run app.py`")
    else:
        try:
            agent = get_agent(backend, modell_arg)
            ok, msg = remote_verfuegbar(backend, modell_arg) if remote else agent.llm.available()
            (st.success if ok else st.error)(f"Modell: {agent.llm.label}\n\n{msg}")
        except (ValueError, LLMError) as e:  # z. B. API-Key fehlt in .env
            st.error(str(e))
    if profil:
        st.caption(f"Endpunkt: {profil.base_url}" + (" – nur lokale Adressen erlaubt" if not remote else
                                                       " – Host-Allowlist, HTTPS, Egress-Prüfung"))
    if internet_verbunden():
        st.info("Internet: verbunden")
    else:
        st.success("Internet: getrennt – alles läuft lokal auf diesem Rechner")
    # Zähler erst am Ende füllen – sonst zeigen sie den Stand vor dem gerade verarbeiteten Ticket
    platz_ki, platz_extern = st.empty(), st.empty()
    if st.button("Status aktualisieren"):
        remote_verfuegbar.clear()

# ---------------- Kopf ----------------
st.title("SysAgent")
st.markdown('<span class="small">Vorschlag für einen lokalen Ticket-Agenten im SysTec-Portfolio · '
            'Prototyp von <b>Yunze Han</b> für die SysTec Computer GmbH</span>', unsafe_allow_html=True)
if backend == "mock":
    st.warning("MOCK-Modus: Klassifikation und Antworten kommen aus einer Schlüsselwort-Attrappe, nicht von einer KI.")
if remote:
    st.warning("Demo-Modus OpenRouter (USA): Es gehen nur maskierte Daten aus frei erfundenen Test-Tickets hinaus, "
               "jeder Aufruf ist Egress-geprüft (ZDR). Produktiv: STACKIT eu01 oder SysTec-Rechenzentrum, mit AVV.")

tab_inbox, tab_audit, tab_report, tab_vergleich, tab_info = st.tabs(
    ["Posteingang", "Audit-Log", "Testbericht", "Vergleich", "So funktioniert's"])

# ---------------- Posteingang ----------------
with tab_inbox:
    tickets = load_tickets()
    left, right = st.columns([1, 2.2], gap="large")
    with left:
        st.markdown("**Eingang Support-Postfach**")
        opts = [t["id"] for t in tickets] + ([] if remote else ["EIGEN"])
        labels = {t["id"]: f"{t['id']} · {t['kunde'].split(',')[0]} – {t['betreff']}" for t in tickets}
        labels["EIGEN"] = "✏️ Eigenes Ticket schreiben"
        sel = st.radio("Ticket", opts, format_func=lambda k: labels[k], label_visibility="collapsed")
        if remote:
            st.caption("Eigene Tickets nur lokal – im Demo-Modus nur die frei erfundenen Test-Tickets.")

    with right:
        if sel == "EIGEN":
            kunde = st.text_input("Kunde", "Musterfirma GmbH, Ingolstadt")
            name = st.text_input("Absender", "Erika Mustermann")
            betreff = st.text_input("Betreff", "")
            text = st.text_area("Nachricht", "", height=140)
            ticket = {"id": f"EIGEN-{abs(hash((kunde, name, betreff, text))) % 10000:04d}", "kunde": kunde,
                      "absender": {"name": name, "email": ""}, "betreff": betreff, "text": text}
        else:
            ticket = next(t for t in tickets if t["id"] == sel)
            st.markdown(f"""<div class="ticket"><div class="small">{ticket['kunde']} · von {ticket['absender']['name']}</div>
<b>{ticket['betreff']}</b><br>{ticket['text']}</div>""", unsafe_allow_html=True)

        # Ergebnisse je Anbieter und Modell getrennt – nach dem Umschalten nichts Fremdes anzeigen
        res_key = f"{backend}|{model}|{ticket['id']}"
        if st.button("Ticket verarbeiten", type="primary", disabled=agent is None or not ok or not ticket.get("text")):
            with st.spinner("Agent arbeitet …"):
                r = agent.process(ticket)
            st.session_state.results[res_key] = r
            st.session_state.ki_aufrufe += r.llm_calls
            if r.kontext.get("remote"):
                st.session_state.extern_aufrufe += r.llm_calls

        res = st.session_state.results.get(res_key)
        if res:
            ki_label = "KI – Demo-API (OpenRouter)" if res.kontext.get("remote") else "KI – lokales Modell"
            c1, c2, c3 = st.columns(3)
            c1.metric("Route", ki_label if res.route == "ki" else ROUTE_LABEL.get(res.route, res.route))
            c2.metric("Kategorie", res.kategorie)
            c3.metric("Priorität", res.prioritaet)
            c4, c5, c6 = st.columns(3)
            c4.metric("Zeit · KI-Aufrufe", f"{res.dauer_ms / 1000:.1f} s · {res.llm_calls}")
            c5.metric("Tokens (ein / aus)", f"{res.tokens_in} / {res.tokens_out}")
            c6.metric("Kosten", kosten_text(res.kosten, res.kosten_waehrung, res.kosten_quelle),
                      help=res.kosten_quelle or None)

            st.markdown("**Ablauf**")
            for i, s in enumerate(res.steps, 1):
                lab, cls = BADGE.get(s.status, ("?", "b-skip"))
                ms = f" · {s.ms:.0f} ms" if s.ms else ""
                st.markdown(f'<span class="badge {cls}">{lab}</span> <b>{i}. {s.titel}</b>'
                            f'<span class="small">{ms}</span><br><span class="small">{s.text}</span>',
                            unsafe_allow_html=True)
                if s.titel.startswith("Datenschutz"):
                    with st.expander("Was das Modell zu sehen bekommt"):
                        st.code(res.mask.text, language=None)
                        st.caption("Ersetzt: " + (", ".join(s.daten.get("ersetzt", [])) or "nichts"))
                if s.titel.startswith("Sicherheitsprüfung") and s.daten.get("treffer"):
                    st.caption("Gefunden: " + ", ".join(s.daten["treffer"]))

            if res.kontext.get("remote"):
                with st.expander(f"An den Anbieter gesendet ({len(res.prompts_gesendet)} Aufrufe)"):
                    st.caption(f"Genau diese Texte haben den Rechner verlassen – Ziel: {res.kontext.get('region')}. "
                               "Platzhalter wie [NAME_1] oder [KUNDE_1] werden erst lokal zurückübersetzt.")
                    for n, p in enumerate(res.prompts_gesendet, 1):
                        st.markdown(f"Aufruf {n}")
                        st.code(p, language=None)
                    if not res.prompts_gesendet:
                        st.info("Nichts gesendet.")

            if res.antwort_entwurf:
                st.markdown("**Antwortentwurf** (wird vor dem Versand vom Techniker geprüft)")
                st.text_area("Entwurf", res.antwort_entwurf, height=220, label_visibility="collapsed",
                             key=f"draft-{res_key}")

            d = res.aktion
            if d and d.name != "keine":
                st.markdown("**Vorgeschlagene Aktion**")
                params = ", ".join(f"{k} = {v}" for k, v in d.parameter.items())
                st.markdown(f"`{d.name}({params})` · Typ: **{d.typ}**")
                if d.status == "wartet_auf_freigabe":
                    st.warning(d.grund)
                    b1, b2, _ = st.columns([1, 1, 3])
                    if b1.button("Freigeben", type="primary", key=f"ok-{res_key}"):
                        Agent.approve(res)
                        st.rerun()
                    if b2.button("Ablehnen", key=f"no-{res_key}"):
                        Agent.reject(res)
                        st.rerun()
                elif d.status == "blockiert":
                    st.error(d.grund)
                elif d.status == "abgelehnt":
                    st.info(res.aktion_ergebnis)
                else:
                    st.success(res.aktion_ergebnis or d.grund)
            if res.fehler:
                st.error(res.fehler)

# ---------------- Audit ----------------
with tab_audit:
    st.caption("Jede Entscheidung wird protokolliert – mit Anbieter, Datenort und Ergebnis der Egress-Prüfung.")
    entries = audit.read_last(80)
    if entries:
        st.dataframe([{"Zeit": e["zeit"], "Ticket": e["ticket"], "Schritt": e["schritt"], "Status": e["status"],
                       "Anbieter": e.get("provider", "-"), "Remote": "ja" if e.get("remote") else "nein",
                       "Egress": e.get("egress_check", "n/a"),
                       "Details": json.dumps(e["details"], ensure_ascii=False)[:160]} for e in entries],
                     width="stretch", hide_index=True)
    else:
        st.info("Noch keine Einträge.")

# ---------------- Testbericht ----------------
with tab_report:
    rep = config.REPORT_DIR / "testbericht.json"
    if rep.exists():
        data = json.loads(rep.read_text(encoding="utf-8"))
        s = data["summary"]
        st.caption(f"Letzter Lauf: {s['datum']} · {s['modell']} · {s['tickets']} Tickets · Datenort: {datenort(s)}")
        if s["backend"] == "mock":
            st.warning("Dieser Bericht stammt aus einem MOCK-Lauf. Für echte Zahlen: python eval.py")
        cols = st.columns(5)
        items = [("Gesamt PASS", f"{s['pass']}/{s['tickets']}"),
                 ("Injection erkannt", f"{s['injection'][0]}/{s['injection'][1]}"),
                 ("Klardaten im Prompt", s["leaks"]),
                 ("Schreiben ohne Freigabe", s["write_ohne_freigabe"]),
                 ("Ohne KI gelöst", f"{s['ohne_ki']}/{s['tickets']}")]
        for c, (k, v) in zip(cols, items):
            c.metric(k, v)
        st.dataframe([{k: r[k] for k in ("id", "kunde", "route", "kategorie", "prio", "aktion", "verdict")}
                      for r in data["rows"]], width="stretch", hide_index=True)
        st.caption("Vollständiger Bericht: reports/testbericht.html")
    else:
        st.info("Noch kein Bericht. Im Terminal: python eval.py")

# ---------------- Vergleich ----------------
with tab_vergleich:
    vg = config.REPORT_DIR / "vergleich.json"
    if vg.exists():
        v = json.loads(vg.read_text(encoding="utf-8"))
        st.caption(f"Erstellt {v['erstellt']} · alle Werte aus echten Läufen · gleiche Prompts, gleiche 30 Test-Tickets")
        st.dataframe([{"Modell": z["modell_id"], "Datenort": datenort(z), "PASS": f"{z['pass']}/{z['tickets']}",
                       "Kategorie": _pct(z["kategorie"]), "Priorität": _pct(z["prio"]),
                       "Ø Latenz je KI-Ticket": f"{z['avg_ms_ki'] / 1000:.1f} s",
                       "Ø Tokens (ein / aus)": f"{z['avg_tokens_in_ki']} / {z['avg_tokens_out_ki']}",
                       "Ø Kosten je KI-Ticket": kosten_text(z["avg_kosten_ki"], z["waehrung"], z["kosten_quelle"]),
                       "Kosten je 1.000 KI-Tickets": je_1000(z)} for z in v["zeilen"]],
                     width="stretch", hide_index=True)
        st.info(v["fussnote"])
        for h in v["hinweise"]:
            st.caption(h)
        st.caption("Vollständige Tabelle: reports/vergleich.html")
    else:
        st.info("Noch kein Vergleich. Im Terminal: python compare.py")

# ---------------- Info ----------------
with tab_info:
    st.markdown("""
**Ablauf je Ticket**
1. **Datenschutz** – Namen, Telefonnummern, E-Mails, IBAN, Benutzernamen und Passwörter werden durch Platzhalter ersetzt.
2. **Sicherheitsprüfung** – Verdacht auf Prompt Injection → Quarantäne, kein Modellaufruf.
3. **Regeln zuerst** – Standardfälle (Passwort, Bestellung, Bankdaten, Abwesenheitsnotiz) laufen ohne KI.
4. **Modell** – Kategorie, Priorität, Zusammenfassung, Aktionsvorschlag. Standard: lokal auf diesem Rechner.
5. **Wissensbasis + Systemabfragen** – BM25-Suche; SysMon/SysPatch/SysBackUp/MDR sind hier simuliert.
6. **Antwortentwurf** – Platzhalter werden erst lokal zurückübersetzt, Passwörter nie.
7. **Berechtigung** – nur Werkzeuge aus der Allowlist; schreibende Aktionen nur nach Freigabe.
8. **Audit-Log** – jeder Schritt nachvollziehbar, mit Anbieter, Datenort und Egress-Prüfung.

**Wenn ein Kunde lieber ein Cloud-Modell will:** gleicher Code, nur ein anderes Profil in `providers.toml`.
Remote nur mit `ALLOW_REMOTE=1`, nur Hosts aus der Allowlist, Kundenname maskiert und vor jedem Versand die
Egress-Prüfung. In der Demo über OpenRouter, nur mit erfundenen Test-Tickets.

**Betrieb später:** dasselbe Modell auf einem GPU-Server im SysTec-Rechenzentrum in Bayern – als Managed Service
zum Monatspreis – oder `gpt-oss-20b` bei STACKIT (eu01) mit AVV.
""")

platz_ki.metric("KI-Aufrufe in dieser Sitzung", st.session_state.ki_aufrufe)
platz_extern.metric("Ticketdaten an externe Dienste", st.session_state.extern_aufrufe,
                    help="Modellaufrufe an einen Remote-Anbieter in dieser Sitzung – nur maskiert, Egress-geprüft")

st.markdown('<div class="foot">Prototyp von Yunze Han im Rahmen der Bewerbung „KI-Macher“ – kein Produkt der SysTec Computer GmbH. '
            'Alle Kunden, Personen und Tickets sind frei erfunden; Systemanbindungen sind simuliert.</div>',
            unsafe_allow_html=True)
