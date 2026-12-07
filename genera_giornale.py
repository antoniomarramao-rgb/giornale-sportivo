import os
import re
import json
import time
import datetime
import requests
from tavily import TavilyClient
from google import genai

GEMINI_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
TAVILY_KEY = (os.environ.get("TAVILY_API_KEY") or "").strip()
TMDB_KEY = (os.environ.get("TMDB_KEY") or "").strip()
FD_KEY = (os.environ.get("FOOTBALL_DATA_KEY") or "").strip()

tavily = TavilyClient(api_key=TAVILY_KEY) if TAVILY_KEY else None
client = genai.Client(api_key=GEMINI_KEY) if GEMINI_KEY else None


def formatta_data_it(valore):
    if not valore:
        return "-"
    s = str(valore).strip()
    m_dt = re.match(r"^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}:\d{2})", s)
    if m_dt:
        return f"{m_dt.group(3)}/{m_dt.group(2)}/{m_dt.group(1)} {m_dt.group(4)}"
    m_d = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m_d:
        return f"{m_d.group(3)}/{m_d.group(2)}/{m_d.group(1)}"
    return s


def pulisci_testo_grezzo(testo):
    if not testo:
        return ""
    t = re.sub(r"#+", " ", str(testo))
    t = re.sub(r"\s*\|\s*", " · ", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    return t


def get_meteo():
    url = "https://api.open-meteo.com/v1/forecast?latitude=45.42&longitude=9.06&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=Europe%2FRome"
    try:
        r = requests.get(url, timeout=10).json()
        daily = r.get("daily", {})
        return {
            "min": daily["temperature_2m_min"][0],
            "max": daily["temperature_2m_max"][0],
            "pioggia": daily["precipitation_probability_max"][0]
        }
    except Exception:
        return {"min": "-", "max": "-", "pioggia": "-"}


def get_tmdb_intrattenimento():
    if not TMDB_KEY:
        return {"serie_tv": [], "film_streaming": [], "film_cinema": []}
    headers = {"accept": "application/json"}
    base = "https://api.themoviedb.org/3"
    dati = {"serie_tv": [], "film_streaming": [], "film_cinema": []}
    try:
        r_tv = requests.get(f"{base}/tv/on_the_air?api_key={TMDB_KEY}&language=it-IT&region=IT", headers=headers, timeout=10).json()
        for item in r_tv.get("results", [])[:8]:
            dati["serie_tv"].append({
                "titolo": item.get("name"),
                "voto": round(item.get("vote_average", 0), 1),
                "data": formatta_data_it(item.get("first_air_date", "")),
                "trama": pulisci_testo_grezzo(item.get("overview", ""))[:180] + "..."
            })
        r_cin = requests.get(f"{base}/movie/now_playing?api_key={TMDB_KEY}&language=it-IT&region=IT", headers=headers, timeout=10).json()
        for item in r_cin.get("results", [])[:8]:
            dati["film_cinema"].append({
                "titolo": item.get("title"),
                "voto": round(item.get("vote_average", 0), 1),
                "data": formatta_data_it(item.get("release_date", "")),
                "trama": pulisci_testo_grezzo(item.get("overview", ""))[:180] + "..."
            })
        r_pop = requests.get(f"{base}/movie/popular?api_key={TMDB_KEY}&language=it-IT&region=IT", headers=headers, timeout=10).json()
        for item in r_pop.get("results", [])[:8]:
            dati["film_streaming"].append({
                "titolo": item.get("title"),
                "voto": round(item.get("vote_average", 0), 1),
                "data": formatta_data_it(item.get("release_date", "")),
                "trama": pulisci_testo_grezzo(item.get("overview", ""))[:180] + "..."
            })
    except Exception as e:
        print("Errore TMDB:", e)
    return dati


def fd_get(endpoint):
    if not FD_KEY:
        return {}
    headers = {"X-Auth-Token": FD_KEY}
    try:
        r = requests.get(f"https://api.football-data.org/v4{endpoint}", headers=headers, timeout=12)
        if r.status_code == 429:
            time.sleep(8)
            r = requests.get(f"https://api.football-data.org/v4{endpoint}", headers=headers, timeout=12)
        if r.status_code == 200:
            return r.json()
        print(f"Football-data status {r.status_code} su {endpoint}")
    except Exception as e:
        print(f"Errore Football-data su {endpoint}:", e)
    return {}


def estrai_dati_competizione(codice_comp, includi_marcatori=False):
    risultato = {"ultimi_risultati": [], "prossime_partite": [], "classifica": [], "marcatori": []}

    match_fin = fd_get(f"/competitions/{codice_comp}/matches?status=FINISHED&limit=10")
    for m in reversed((match_fin.get("matches") or [])[-8:]):
        risultato["ultimi_risultati"].append({
            "casa": m["homeTeam"].get("shortName") or m["homeTeam"].get("name"),
            "ospite": m["awayTeam"].get("shortName") or m["awayTeam"].get("name"),
            "gol_casa": (m.get("score") or {}).get("fullTime", {}).get("home"),
            "gol_ospite": (m.get("score") or {}).get("fullTime", {}).get("away"),
            "data": formatta_data_it((m.get("utcDate") or "")[:10])
        })

    time.sleep(2)
    match_next = fd_get(f"/competitions/{codice_comp}/matches?status=SCHEDULED&limit=10")
    for m in (match_next.get("matches") or [])[:10]:
        risultato["prossime_partite"].append({
            "casa": m["homeTeam"].get("shortName") or m["homeTeam"].get("name"),
            "ospite": m["awayTeam"].get("shortName") or m["awayTeam"].get("name"),
            "data": formatta_data_it((m.get("utcDate") or "")[:16])
        })

    time.sleep(2)
    stand = fd_get(f"/competitions/{codice_comp}/standings")
    for s in (stand.get("standings") or []):
        if s.get("type") == "TOTAL":
            for row in (s.get("table") or [])[:20]:
                risultato["classifica"].append({
                    "pos": row.get("position"),
                    "squadra": row["team"].get("shortName") or row["team"].get("name"),
                    "pg": row.get("playedGames"),
                    "v": row.get("won"),
                    "p": row.get("draw"),
                    "s": row.get("lost"),
                    "pt": row.get("points")
                })
            break

    if includi_marcatori:
        time.sleep(2)
        scorers = fd_get(f"/competitions/{codice_comp}/scorers?limit=10")
        for idx, sc in enumerate((scorers.get("scorers") or [])[:10], start=1):
            player = sc.get("player") or {}
            team = sc.get("team") or {}
            risultato["marcatori"].append({
                "pos": idx,
                "giocatore": player.get("name", ""),
                "squadra": team.get("shortName") or team.get("name", ""),
                "gol": sc.get("goals", 0)
            })

    return risultato


def get_f1_dati():
    dati = {"classifica_piloti": [], "ultima_gara": None, "prossima_gara": None, "ultimi_risultati": [], "prossime_gare": []}
    try:
        r_stand = requests.get("https://api.jolpi.ca/ergast/f1/current/driverStandings.json", timeout=10).json()
        lists = (r_stand.get("MRData") or {}).get("StandingsTable", {}).get("StandingsLists", [])
        if lists:
            for d in (lists[0].get("DriverStandings") or [])[:15]:
                pilota = d.get("Driver", {})
                costr = (d.get("Constructors") or [{}])[0]
                dati["classifica_piloti"].append({
                    "pos": d.get("position"),
                    "pilota": f"{pilota.get('givenName', '')} {pilota.get('familyName', '')}".strip(),
                    "team": costr.get("name", ""),
                    "pt": d.get("points")
                })
    except Exception as e:
        print("Errore Jolpica F1 standings:", e)

    try:
        r_last = requests.get("https://api.jolpi.ca/ergast/f1/current/last/results.json", timeout=10).json()
        races = (r_last.get("MRData") or {}).get("RaceTable", {}).get("Races", [])
        if races:
            race = races[0]
            data_it = formatta_data_it(race.get("date"))
            podio = []
            for res in (race.get("Results") or [])[:5]:
                p = res.get("Driver", {})
                c = (res.get("Constructors") or [{}])[0]
                nome_p = f"{p.get('givenName', '')} {p.get('familyName', '')}".strip()
                if int(res.get("position", 99)) <= 3:
                    podio.append(f"{res.get('position')}° {p.get('familyName', '')}")
                dati["ultimi_risultati"].append({
                    "evento": f"{race.get('raceName')} — {res.get('position')}° {nome_p} ({c.get('name', '')})",
                    "esito": res.get("status", "Arrivo"),
                    "data": data_it
                })
            dati["ultima_gara"] = {
                "nome": race.get("raceName"),
                "data": data_it,
                "podio": " | ".join(podio)
            }
    except Exception as e:
        print("Errore Jolpica F1 last:", e)

    try:
        r_next = requests.get("https://api.jolpi.ca/ergast/f1/current/next.json", timeout=10).json()
        races = (r_next.get("MRData") or {}).get("RaceTable", {}).get("Races", [])
        if races:
            race = races[0]
            data_it = formatta_data_it(race.get("date"))
            dati["prossima_gara"] = {
                "nome": race.get("raceName"),
                "circuito": (race.get("Circuit") or {}).get("circuitName", ""),
                "data": data_it
            }
            dati["prossime_gare"].append({
                "evento": f"{race.get('raceName')} ({(race.get('Circuit') or {}).get('circuitName', '')})",
                "data": data_it
            })
    except Exception as e:
        print("Errore Jolpica F1 next:", e)

    return dati


def cerca_notizie_tavily(query, max_results=4):
    if not tavily:
        return []
    try:
        res = tavily.search(query=query, search_depth="basic", max_results=max_results, include_answer=False)
        items = []
        for r in res.get("results", []):
            titolo = pulisci_testo_grezzo(r.get("title", ""))
            contenuto = pulisci_testo_grezzo(r.get("content", ""))
            items.append({"titolo": titolo, "contenuto": contenuto})
        return items
    except Exception as e:
        print(f"Errore Tavily su '{query}':", e)
        return []


def formatta_fonti_testo(items):
    if not items:
        return "Nessuna fonte recente trovata."
    return "\n".join([f"- {it['titolo']}: {it['contenuto'][:240]}" for it in items])


def estrai_json_sicuro(raw_text):
    if not raw_text:
        return None
    t = raw_text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s*```$", "", t)
    match = re.search(r"\{.*\}", t, flags=re.DOTALL)
    candidate = match.group(0) if match else t
    try:
        return json.loads(candidate)
    except Exception:
        return None


def chiudi_json_ai(prompt):
    if not client:
        return None
    for modello in ["gemini-2.5-flash", "gemini-2.0-flash"]:
        try:
            resp = client.models.generate_content(model=modello, contents=prompt)
            parsed = estrai_json_sicuro(resp.text)
            if isinstance(parsed, dict):
                return parsed
        except Exception as e:
            print(f"Errore {modello}:", e)
            time.sleep(1)
    return None


def riempi_fallback_sport_da_tavily(blocco_sport, items_tavily, data_oggi_it):
    b = blocco_sport or {}
    if not b.get("ultimi_risultati") and items_tavily:
        b["ultimi_risultati"] = [
            {
                "evento": it["titolo"][:80],
                "esito": it["contenuto"][:95] + ("..." if len(it["contenuto"]) > 95 else ""),
                "data": data_oggi_it
            }
            for it in items_tavily[:3]
        ]
    if not b.get("prossime_gare") and items_tavily:
        b["prossime_gare"] = [
            {
                "evento": f"Aggiornamento: {it['titolo'][:75]}",
                "data": data_oggi_it
            }
            for it in items_tavily[:2]
        ]
    if not b.get("classifica"):
        b["classifica"] = []
    return b


def riempi_fallback_calcio_da_tavily(blocco_calcio, items_tavily, data_oggi_it):
    b = blocco_calcio or {}
    if not b.get("ultimi_risultati") and items_tavily:
        b["ultimi_risultati"] = [
            {
                "casa": it["titolo"][:42],
                "ospite": it["contenuto"][:55],
                "gol_casa": "-",
                "gol_ospite": "-",
                "data": data_oggi_it
            }
            for it in items_tavily[:3]
        ]
    if not b.get("prossime_partite") and items_tavily:
        b["prossime_partite"] = [
            {
                "casa": it["titolo"][:55],
                "ospite": "Calendario / Aggiornamento",
                "data": data_oggi_it
            }
            for it in items_tavily[:2]
        ]
    if not b.get("classifica"):
        b["classifica"] = []
    return b


def genera_blocco_1_editoriali_e_coppe(data_oggi_it, fonti_map):
    default_b1 = {
        "prima_pagina": {
            "titolo_principale": f"Edizione Sportiva del {data_oggi_it}",
            "occhiello": "Primo Piano",
            "editoriale": "Aggiornamento sulle principali notizie sportive della giornata.",
            "spalla": [it["titolo"][:85] for it in fonti_map["sport"][:3]]
        },
        "juventus": {
            "titolo": "Pianeta Juventus",
            "articoli": [
                {
                    "occhiello": "Campo & Squadra",
                    "titolo": "Ultime novità in casa Juventus",
                    "paragrafi": [it["contenuto"][:220] for it in fonti_map["juve"][:2]] or ["Aggiornamento in corso."]
                }
            ],
            "schede": []
        },
        "nazionale": {
            "titolo": "Nazionale Italiana",
            "articoli": [
                {
                    "occhiello": "Azzurri",
                    "titolo": "Quadro e notizie sulla Nazionale Italiana",
                    "paragrafi": [it["contenuto"][:220] for it in fonti_map["nazionale"][:2]] or ["Aggiornamento in corso."]
                }
            ]
        },
        "coppe_dati": {
            "europa_league": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []},
            "conference_league": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []}
        }
    }

    prompt = f"""
Oggi è {data_oggi_it}. Sei il caporedattore di un quotidiano sportivo italiano.
Usa SOLO informazioni coerenti con {data_oggi_it} e con le fonti sotto. Tutte le date in formato gg/mm/aaaa.
Per Europa League e Conference League inserisci solo dati (risultati, prossime partite, classifica), niente articoli narrativi.
Rispondi SOLO con JSON valido.

FONTI SPORT: {formatta_fonti_testo(fonti_map["sport"])}
FONTI JUVENTUS: {formatta_fonti_testo(fonti_map["juve"])}
FONTI NAZIONALE: {formatta_fonti_testo(fonti_map["nazionale"])}
FONTI COPPE: {formatta_fonti_testo(fonti_map["coppe"])}

JSON:
{{
  "prima_pagina": {{
    "titolo_principale": "Titolo del {data_oggi_it}",
    "occhiello": "Primo Piano",
    "editoriale": "Articolo di apertura chiaro e completo (100-140 parole)",
    "spalla": ["Flash 1", "Flash 2", "Flash 3"]
  }},
  "juventus": {{
    "titolo": "Pianeta Juventus",
    "articoli": [
      {{"occhiello": "Campo", "titolo": "Titolo 1", "paragrafi": ["Paragrafo 1", "Paragrafo 2"]}},
      {{"occhiello": "Mercato & Rosa", "titolo": "Titolo 2", "paragrafi": ["Paragrafo 1", "Paragrafo 2"]}}
    ],
    "schede": [
      {{"etichetta": "Dal Campo", "testo": "Nota sintetica"}},
      {{"etichetta": "Mercato", "testo": "Nota sintetica"}}
    ]
  }},
  "nazionale": {{
    "titolo": "Speciale Nazionale Italiana",
    "articoli": [
      {{"occhiello": "Azzurri", "titolo": "Titolo 1", "paragrafi": ["Paragrafo 1", "Paragrafo 2"]}},
      {{"occhiello": "Convocati & Impegni", "titolo": "Titolo 2", "paragrafi": ["Paragrafo 1", "Paragrafo 2"]}}
    ]
  }},
  "coppe_dati": {{
    "europa_league": {{
      "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "{data_oggi_it}"}}],
      "prossime_partite": [{{"casa": "", "ospite": "", "data": "{data_oggi_it}"}}],
      "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
    }},
    "conference_league": {{
      "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "{data_oggi_it}"}}],
      "prossime_partite": [{{"casa": "", "ospite": "", "data": "{data_oggi_it}"}}],
      "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
    }}
  }}
}}
"""
    parsed = chiudi_json_ai(prompt)
    out = parsed if isinstance(parsed, dict) else default_b1

    cd = out.setdefault("coppe_dati", {})
    cd["europa_league"] = riempi_fallback_calcio_da_tavily(cd.get("europa_league"), fonti_map["coppe"], data_oggi_it)
    cd["conference_league"] = riempi_fallback_calcio_da_tavily(cd.get("conference_league"), fonti_map["coppe"], data_oggi_it)

    for k_c in ["europa_league", "conference_league"]:
        for r in cd[k_c].get("ultimi_risultati", []):
            r["data"] = formatta_data_it(r.get("data"))
        for p in cd[k_c].get("prossime_partite", []):
            p["data"] = formatta_data_it(p.get("data"))

    return out


def genera_blocco_2_calcio_minori_e_sport(data_oggi_it, fonti_map):
    prompt = f"""
Oggi è {data_oggi_it}. Estrai SOLO dati sintetici (ultimi risultati, prossime partite/gare, classifiche) in formato italiano gg/mm/aaaa.
Niente articoli narrativi lunghi. Rispondi SOLO con JSON valido.

SERIE B: {formatta_fonti_testo(fonti_map["serie_b"])}
SERIE C (GIRONI A, B, C): {formatta_fonti_testo(fonti_map["serie_c"])}
REGGINA: {formatta_fonti_testo(fonti_map["reggina"])}
BASKET SERIE A: {formatta_fonti_testo(fonti_map["basket_lba"])}
EUROLEGA: {formatta_fonti_testo(fonti_map["eurolega"])}
TENNIS: {formatta_fonti_testo(fonti_map["tennis"])}
CICLISMO: {formatta_fonti_testo(fonti_map["ciclismo"])}
MOTOGP: {formatta_fonti_testo(fonti_map["motogp"])}
SCI ALPINO: {formatta_fonti_testo(fonti_map["sci"])}
BIATHLON: {formatta_fonti_testo(fonti_map["biathlon"])}
NUOTO: {formatta_fonti_testo(fonti_map["nuoto"])}
ATLETICA: {formatta_fonti_testo(fonti_map["atletica"])}

JSON:
{{
  "serie_b": {{
    "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "{data_oggi_it}"}}],
    "prossime_partite": [{{"casa": "", "ospite": "", "data": "{data_oggi_it}"}}],
    "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
  }},
  "serie_c": {{
    "girone_a": {{"ultimi_risultati": [], "prossime_partite": [], "classifica": []}},
    "girone_b": {{"ultimi_risultati": [], "prossime_partite": [], "classifica": []}},
    "girone_c": {{"ultimi_risultati": [], "prossime_partite": [], "classifica": []}}
  }},
  "reggina": {{
    "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "{data_oggi_it}"}}],
    "prossime_partite": [{{"casa": "", "ospite": "", "data": "{data_oggi_it}"}}],
    "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
  }},
  "basket_serie_a": {{"ultimi_risultati": [{{"evento": "", "esito": "", "data": "{data_oggi_it}"}}], "prossime_gare": [{{"evento": "", "data": "{data_oggi_it}"}}], "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]}},
  "eurolega": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}},
  "tennis": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}},
  "ciclismo": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}},
  "motogp": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}},
  "sci_alpino": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}},
  "biathlon": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}},
  "nuoto": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}},
  "atletica": {{"ultimi_risultati": [], "prossime_gare": [], "classifica": []}}
}}
"""
    parsed = chiudi_json_ai(prompt) or {}

    parsed["serie_b"] = riempi_fallback_calcio_da_tavily(parsed.get("serie_b"), fonti_map["serie_b"], data_oggi_it)
    parsed["reggina"] = riempi_fallback_calcio_da_tavily(parsed.get("reggina"), fonti_map["reggina"], data_oggi_it)

    sc = parsed.setdefault("serie_c", {})
    for g in ["girone_a", "girone_b", "girone_c"]:
        sc[g] = riempi_fallback_calcio_da_tavily(sc.get(g), fonti_map["serie_c"], data_oggi_it)
        for r in sc[g].get("ultimi_risultati", []):
            r["data"] = formatta_data_it(r.get("data"))
        for p in sc[g].get("prossime_partite", []):
            p["data"] = formatta_data_it(p.get("data"))

    for k_c in ["serie_b", "reggina"]:
        for r in parsed[k_c].get("ultimi_risultati", []):
            r["data"] = formatta_data_it(r.get("data"))
        for p in parsed[k_c].get("prossime_partite", []):
            p["data"] = formatta_data_it(p.get("data"))

    mappa_sport = {
        "basket_serie_a": "basket_lba",
        "eurolega": "eurolega",
        "tennis": "tennis",
        "ciclismo": "ciclismo",
        "motogp": "motogp",
        "sci_alpino": "sci",
        "biathlon": "biathlon",
        "nuoto": "nuoto",
        "atletica": "atletica"
    }
    for k_json, k_fonte in mappa_sport.items():
        parsed[k_json] = riempi_fallback_sport_da_tavily(parsed.get(k_json), fonti_map[k_fonte], data_oggi_it)
        for r in parsed[k_json].get("ultimi_risultati", []):
            r["data"] = formatta_data_it(r.get("data"))
        for p in parsed[k_json].get("prossime_gare", []):
            p["data"] = formatta_data_it(p.get("data"))

    return parsed


def genera_blocco_3_tv_e_almanacco(data_oggi_it, fonti_map):
    default_tv = {
        "sintesi": f"Palinsesto sportivo del {data_oggi_it}",
        "eventi": [
            {
                "ora": "TV / Streaming",
                "sport": "Sport",
                "evento": it["titolo"][:80],
                "canale": "Vedi programmazione"
            }
            for it in fonti_map["guida_tv"][:6]
        ]
    }
    default_alm = {
        "santo_del_giorno": f"Santo del giorno ({data_oggi_it}) — aggiornamento in corso",
        "oroscopo": "Giornata favorevole per organizzare impegni e recupero fisico. Segni di terra e acqua in evidenza."
    }

    prompt = f"""
Oggi è {data_oggi_it}. Crea una guida TV sportiva tabellare ordinata e le rubriche Santo del Giorno e Oroscopo per {data_oggi_it}.
Rispondi SOLO con JSON valido.

FONTI GUIDA TV: {formatta_fonti_testo(fonti_map["guida_tv"])}
FONTI SANTO E OROSCOPO: {formatta_fonti_testo(fonti_map["almanacco"])}

JSON:
{{
  "guida_tv": {{
    "sintesi": "Palinsesto sportivo del {data_oggi_it}",
    "eventi": [
      {{"ora": "HH:MM", "sport": "Disciplina", "evento": "Evento o partita", "canale": "Canale o Piattaforma"}}
    ]
  }},
  "almanacco": {{
    "santo_del_giorno": "Nome del santo del {data_oggi_it}",
    "oroscopo": "Oroscopo sintetico e leggibile per i 12 segni"
  }}
}}
"""
    parsed = chiudi_json_ai(prompt) or {}

    gtv = parsed.get("guida_tv") or {}
    eventi_puliti = []
    for ev in (gtv.get("eventi") or []):
        if isinstance(ev, dict) and (ev.get("evento") or ev.get("sport")):
            eventi_puliti.append({
                "ora": pulisci_testo_grezzo(ev.get("ora", "-")),
                "sport": pulisci_testo_grezzo(ev.get("sport", "Sport")),
                "evento": pulisci_testo_grezzo(ev.get("evento", "")),
                "canale": pulisci_testo_grezzo(ev.get("canale", "TV / Streaming"))
            })
    if not eventi_puliti:
        eventi_puliti = default_tv["eventi"]

    guida_finale = {
        "sintesi": pulisci_testo_grezzo(gtv.get("sintesi") or default_tv["sintesi"]),
        "eventi": eventi_puliti
    }

    alm_raw = parsed.get("almanacco") or {}
    alm_finale = {
        "santo_del_giorno": pulisci_testo_grezzo(alm_raw.get("santo_del_giorno") or default_alm["santo_del_giorno"]),
        "oroscopo": pulisci_testo_grezzo(alm_raw.get("oroscopo") or default_alm["oroscopo"])
    }

    return guida_finale, alm_finale


def main():
    adesso = datetime.datetime.now()
    oggi_aggiornamento = adesso.strftime("%d/%m/%Y %H:%M")
    data_oggi_it = adesso.strftime("%d/%m/%Y")

    fonti_map = {
        "sport": cerca_notizie_tavily(f"notizie sport oggi {data_oggi_it} calcio tennis motori", 4),
        "juve": cerca_notizie_tavily(f"Juventus notizie oggi {data_oggi_it} squadra campo mercato", 4),
        "nazionale": cerca_notizie_tavily(f"Nazionale italiana calcio oggi {data_oggi_it} convocati partite", 3),
        "coppe": cerca_notizie_tavily(f"Europa League Conference League risultati classifica oggi {data_oggi_it}", 4),
        "serie_b": cerca_notizie_tavily(f"Serie B risultati classifica prossime partite oggi {data_oggi_it}", 3),
        "serie_c": cerca_notizie_tavily(f"Serie C girone A B C risultati classifica oggi {data_oggi_it}", 4),
        "reggina": cerca_notizie_tavily(f"Reggina risultati classifica prossima partita oggi {data_oggi_it}", 3),
        "basket_lba": cerca_notizie_tavily(f"basket Serie A LBA risultati classifica oggi {data_oggi_it}", 3),
        "eurolega": cerca_notizie_tavily(f"Eurolega basket risultati classifica oggi {data_oggi_it}", 3),
        "tennis": cerca_notizie_tavily(f"tennis ATP WTA risultati classifica tornei oggi {data_oggi_it}", 3),
        "ciclismo": cerca_notizie_tavily(f"ciclismo risultati classifica prossime gare oggi {data_oggi_it}", 3),
        "motogp": cerca_notizie_tavily(f"MotoGP risultati classifica prossima gara oggi {data_oggi_it}", 3),
        "sci": cerca_notizie_tavily(f"sci alpino Coppa del Mondo risultati classifica oggi {data_oggi_it}", 3),
        "biathlon": cerca_notizie_tavily(f"biathlon Coppa del Mondo risultati classifica oggi {data_oggi_it}", 3),
        "nuoto": cerca_notizie_tavily(f"nuoto risultati classifiche prossime gare oggi {data_oggi_it}", 3),
        "atletica": cerca_notizie_tavily(f"atletica leggera risultati classifiche oggi {data_oggi_it}", 3),
        "guida_tv": cerca_notizie_tavily(f"diretta tv sport oggi {data_oggi_it} calcio basket tennis motori sci", 4),
        "almanacco": cerca_notizie_tavily(f"santo del giorno oroscopo oggi {data_oggi_it}", 3)
    }

    serie_a_dati = estrai_dati_competizione("SA", includi_marcatori=True)
    champions_dati = estrai_dati_competizione("CL", includi_marcatori=False)
    f1_dati = get_f1_dati()

    b1 = genera_blocco_1_editoriali_e_coppe(data_oggi_it, fonti_map)
    time.sleep(1)
    dati_sport = genera_blocco_2_calcio_minori_e_sport(data_oggi_it, fonti_map)
    time.sleep(1)
    guida_tv, almanacco = genera_blocco_3_tv_e_almanacco(data_oggi_it, fonti_map)

    ai_contenuti = {
        "prima_pagina": b1.get("prima_pagina"),
        "juventus": b1.get("juventus"),
        "nazionale": b1.get("nazionale"),
        "coppe_dati": b1.get("coppe_dati"),
        "dati_sport": dati_sport,
        "guida_tv": guida_tv,
        "almanacco": almanacco
    }

    intrattenimento = get_tmdb_intrattenimento()
    meteo = get_meteo()

    output = {
        "aggiornamento": oggi_aggiornamento,
        "meteo": meteo,
        "ai": ai_contenuti,
        "calcio": {
            "serie_a": serie_a_dati,
            "champions": champions_dati
        },
        "f1": f1_dati,
        "intrattenimento": intrattenimento
    }

    os.makedirs("docs", exist_ok=True)
    with open("docs/dati_giornale.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("Giornale aggiornato con successo (3 blocchi AI + fallback strutturati)!")


if __name__ == "__main__":
    main()
