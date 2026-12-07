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


def cerca_notizie_tavily(query, max_results=5):
    if not tavily:
        return ""
    try:
        res = tavily.search(query=query, search_depth="basic", max_results=max_results, include_answer=False)
        testi = []
        for r in res.get("results", []):
            titolo = pulisci_testo_grezzo(r.get("title", ""))
            contenuto = pulisci_testo_grezzo(r.get("content", ""))
            testi.append(f"- {titolo}: {contenuto}")
        return "\n".join(testi)
    except Exception as e:
        print(f"Errore Tavily su '{query}':", e)
        return ""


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


def genera_contenuti_ai(
    data_oggi_it,
    fonti_sport, fonti_juve, fonti_nazionale, fonti_coppe,
    fonti_serie_b, fonti_serie_c, fonti_reggina,
    fonti_basket_lba, fonti_eurolega, fonti_tennis, fonti_ciclismo, fonti_motogp,
    fonti_sci, fonti_biathlon, fonti_nuoto, fonti_atletica,
    fonti_guida_tv, fonti_almanacco
):
    fallback = {
        "prima_pagina": {
            "titolo_principale": f"Edizione del {data_oggi_it}",
            "occhiello": "Primo Piano Sportivo",
            "editoriale": "Aggiornamento editoriale in corso per la giornata odierna.",
            "spalla": []
        },
        "juventus": {
            "titolo": "Pianeta Juventus",
            "articoli": [
                {
                    "occhiello": "Cronaca & Campo",
                    "titolo": "Analisi e ultime novità in casa bianconera",
                    "paragrafi": ["Aggiornamento in corso sulle ultime sfide, condizioni della rosa e preparazione."]
                },
                {
                    "occhiello": "Spogliatoio & Mercato",
                    "titolo": "Scelte tecniche e movimenti sul fronte societario",
                    "paragrafi": ["Approfondimento sulle prossime mosse tecniche e di mercato."]
                }
            ],
            "schede": []
        },
        "nazionale": {
            "titolo": "Nazionale Italiana",
            "articoli": [
                {
                    "occhiello": "Azzurri",
                    "titolo": "Quadro tecnico e impegni della Nazionale",
                    "paragrafi": ["Aggiornamento sulle ultime novità riguardanti gli Azzurri."]
                },
                {
                    "occhiello": "Rosa & Prospettive",
                    "titolo": "Convocazioni, stato di forma e prossimi appuntamenti",
                    "paragrafi": ["Dettagli sulle scelte dello staff e sulle prossime sfide in programma."]
                }
            ]
        },
        "coppe_dati": {
            "europa_league": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []},
            "conference_league": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []}
        },
        "dati_sport": {
            "serie_b": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []},
            "serie_c": {
                "girone_a": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []},
                "girone_b": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []},
                "girone_c": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []}
            },
            "reggina": {"ultimi_risultati": [], "prossime_partite": [], "classifica": []},
            "basket_serie_a": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "eurolega": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "tennis": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "ciclismo": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "motogp": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "sci_alpino": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "biathlon": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "nuoto": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []},
            "atletica": {"ultimi_risultati": [], "prossime_gare": [], "classifica": []}
        },
        "guida_tv": {"sintesi": f"Palinsesto sportivo del {data_oggi_it}", "eventi": []},
        "almanacco": {"santo_del_giorno": "In aggiornamento", "oroscopo": "In aggiornamento."}
    }

    if not client:
        return fallback

    prompt = f"""
Oggi è {data_oggi_it}. Sei il caporedattore di un quotidiano sportivo italiano.
Usa SOLO informazioni coerenti con la data odierna ({data_oggi_it}) e con le fonti fornite. Non citare date vecchie spacciandole per oggi.
Restituisci ESCLUSIVAMENTE un oggetto JSON valido (niente markdown ```json, niente testo extra fuori dal JSON).
Tutte le date nei campi "data" devono essere in formato italiano gg/mm/aaaa (o gg/mm/aaaa HH:MM).
Per le pagine di dati sportivi (Serie B, Serie C sui 3 gironi, Reggina, Basket, Eurolega, Tennis, Ciclismo, MotoGP, Sci Alpino, Biathlon, Nuoto, Atletica, Europa League, Conference League) NON scrivere articoli narrativi lunghi: inserisci solo dati sintetici e ordinati di ultimi risultati, prossime partite/gare e classifiche.
Per "guida_tv", restituisci una lista ordinata di eventi con "ora", "sport", "evento" e "canale" per una tabella pulita.

FONTI SPORT OGGI:
{fonti_sport}

FONTI JUVENTUS:
{fonti_juve}

FONTI NAZIONALE ITALIANA:
{fonti_nazionale}

FONTI COPPE EUROPEE (EUROPA LEAGUE / CONFERENCE LEAGUE):
{fonti_coppe}

FONTI SERIE B:
{fonti_serie_b}

FONTI SERIE C (GIRONI A, B, C):
{fonti_serie_c}

FONTI REGGINA:
{fonti_reggina}

FONTI BASKET SERIE A:
{fonti_basket_lba}

FONTI EUROLEGA:
{fonti_eurolega}

FONTI TENNIS:
{fonti_tennis}

FONTI CICLISMO:
{fonti_ciclismo}

FONTI MOTOGP:
{fonti_motogp}

FONTI SCI ALPINO:
{fonti_sci}

FONTI BIATHLON:
{fonti_biathlon}

FONTI NUOTO:
{fonti_nuoto}

FONTI ATLETICA:
{fonti_atletica}

FONTI GUIDA TV:
{fonti_guida_tv}

FONTI SANTO E OROSCOPO:
{fonti_almanacco}

Schema JSON richiesto:
{{
  "prima_pagina": {{
    "titolo_principale": "Titolo principale aggiornato al {data_oggi_it}",
    "occhiello": "Occhiello sintetico",
    "editoriale": "Articolo di apertura chiaro e completo in italiano (120-160 parole)",
    "spalla": ["Flash 1", "Flash 2", "Flash 3"]
  }},
  "juventus": {{
    "titolo": "Pianeta Juventus",
    "articoli": [
      {{
        "occhiello": "Campo & Risultati",
        "titolo": "Titolo articolo 1 sulla Juventus",
        "paragrafi": ["Paragrafo 1", "Paragrafo 2"]
      }},
      {{
        "occhiello": "Squadra & Mercato",
        "titolo": "Titolo articolo 2 su indiscrezioni e mercato",
        "paragrafi": ["Paragrafo 1", "Paragrafo 2"]
      }}
    ],
    "schede": [
      {{"etichetta": "Dal Campo", "testo": "Nota sintetica"}},
      {{"etichetta": "Mercato", "testo": "Nota sintetica"}}
    ]
  }},
  "nazionale": {{
    "titolo": "Speciale Nazionale Italiana",
    "articoli": [
      {{
        "occhiello": "Azzurri",
        "titolo": "Titolo articolo 1 sulla Nazionale",
        "paragrafi": ["Paragrafo 1", "Paragrafo 2"]
      }},
      {{
        "occhiello": "Tecnica & Calendario",
        "titolo": "Titolo articolo 2 su convocati e impegni",
        "paragrafi": ["Paragrafo 1", "Paragrafo 2"]
      }}
    ]
  }},
  "coppe_dati": {{
    "europa_league": {{
      "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "gg/mm/aaaa"}}],
      "prossime_partite": [{{"casa": "", "ospite": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
    }},
    "conference_league": {{
      "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "gg/mm/aaaa"}}],
      "prossime_partite": [{{"casa": "", "ospite": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
    }}
  }},
  "dati_sport": {{
    "serie_b": {{
      "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "gg/mm/aaaa"}}],
      "prossime_partite": [{{"casa": "", "ospite": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
    }},
    "serie_c": {{
      "girone_a": {{
        "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "gg/mm/aaaa"}}],
        "prossime_partite": [{{"casa": "", "ospite": "", "data": "gg/mm/aaaa"}}],
        "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
      }},
      "girone_b": {{
        "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "gg/mm/aaaa"}}],
        "prossime_partite": [{{"casa": "", "ospite": "", "data": "gg/mm/aaaa"}}],
        "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
      }},
      "girone_c": {{
        "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "gg/mm/aaaa"}}],
        "prossime_partite": [{{"casa": "", "ospite": "", "data": "gg/mm/aaaa"}}],
        "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
      }}
    }},
    "reggina": {{
      "ultimi_risultati": [{{"casa": "", "ospite": "", "gol_casa": "", "gol_ospite": "", "data": "gg/mm/aaaa"}}],
      "prossime_partite": [{{"casa": "", "ospite": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "squadra": "", "pg": 0, "v": 0, "p": 0, "s": 0, "pt": 0}}]
    }},
    "basket_serie_a": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "eurolega": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "tennis": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "ciclismo": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "motogp": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "sci_alpino": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "biathlon": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "nuoto": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }},
    "atletica": {{
      "ultimi_risultati": [{{"evento": "", "esito": "", "data": "gg/mm/aaaa"}}],
      "prossime_gare": [{{"evento": "", "data": "gg/mm/aaaa"}}],
      "classifica": [{{"pos": 1, "voce": "", "valore": ""}}]
    }}
  }},
  "guida_tv": {{
    "sintesi": "Palinsesto sportivo di oggi {data_oggi_it}",
    "eventi": [
      {{"ora": "HH:MM", "sport": "Disciplina", "evento": "Titolo evento o partita", "canale": "Canale o Piattaforma"}}
    ]
  }},
  "almanacco": {{
    "santo_del_giorno": "Santo del giorno del {data_oggi_it}",
    "oroscopo": "Oroscopo del giorno per i 12 segni"
  }}
}}
"""
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )
        parsed = estrai_json_sicuro(response.text)
        if isinstance(parsed, dict) and "prima_pagina" in parsed:
            for key_coppa in ["europa_league", "conference_league"]:
                c_obj = (parsed.get("coppe_dati") or {}).get(key_coppa) or {}
                for r in c_obj.get("ultimi_risultati") or []:
                    r["data"] = formatta_data_it(r.get("data"))
                for p in c_obj.get("prossime_partite") or []:
                    p["data"] = formatta_data_it(p.get("data"))

            ds = parsed.get("dati_sport") or {}
            for k_calcio in ["serie_b", "reggina"]:
                obj = ds.get(k_calcio) or {}
                for r in obj.get("ultimi_risultati") or []:
                    r["data"] = formatta_data_it(r.get("data"))
                for p in obj.get("prossime_partite") or []:
                    p["data"] = formatta_data_it(p.get("data"))

            sc_obj = ds.get("serie_c") or {}
            for g in ["girone_a", "girone_b", "girone_c"]:
                g_obj = sc_obj.get(g) or {}
                for r in g_obj.get("ultimi_risultati") or []:
                    r["data"] = formatta_data_it(r.get("data"))
                for p in g_obj.get("prossime_partite") or []:
                    p["data"] = formatta_data_it(p.get("data"))

            for k_sport in ["basket_serie_a", "eurolega", "tennis", "ciclismo", "motogp", "sci_alpino", "biathlon", "nuoto", "atletica"]:
                s_obj = ds.get(k_sport) or {}
                for r in s_obj.get("ultimi_risultati") or []:
                    r["data"] = formatta_data_it(r.get("data"))
                for p in s_obj.get("prossime_gare") or []:
                    p["data"] = formatta_data_it(p.get("data"))

            gtv = parsed.get("guida_tv") or {}
            gtv["sintesi"] = pulisci_testo_grezzo(gtv.get("sintesi", ""))
            eventi_puliti = []
            for ev in (gtv.get("eventi") or []):
                if isinstance(ev, dict):
                    eventi_puliti.append({
                        "ora": pulisci_testo_grezzo(ev.get("ora", "-")),
                        "sport": pulisci_testo_grezzo(ev.get("sport", "Sport")),
                        "evento": pulisci_testo_grezzo(ev.get("evento", "")),
                        "canale": pulisci_testo_grezzo(ev.get("canale", "TV / Streaming"))
                    })
            gtv["eventi"] = eventi_puliti
            parsed["guida_tv"] = gtv

            return parsed
    except Exception as e:
        print("Errore Gemini:", e)
    return fallback


def main():
    adesso = datetime.datetime.now()
    oggi_aggiornamento = adesso.strftime("%d/%m/%Y %H:%M")
    data_oggi_it = adesso.strftime("%d/%m/%Y")

    fonti_sport = cerca_notizie_tavily(f"notizie sport oggi {data_oggi_it} calcio tennis motori", 5)
    fonti_juve = cerca_notizie_tavily(f"Juventus notizie oggi {data_oggi_it} squadra campo mercato", 5)
    fonti_nazionale = cerca_notizie_tavily(f"Nazionale italiana calcio oggi {data_oggi_it} convocati partite", 4)
    fonti_coppe = cerca_notizie_tavily(
        f"Europa League Conference League risultati classifica partite oggi {data_oggi_it}",
        5
    )
    fonti_serie_b = cerca_notizie_tavily(f"Serie B risultati classifica prossime partite oggi {data_oggi_it}", 4)
    fonti_serie_c = cerca_notizie_tavily(
        f"Serie C girone A B C risultati classifica prossime partite oggi {data_oggi_it}",
        5
    )
    fonti_reggina = cerca_notizie_tavily(f"Reggina risultati classifica prossima partita oggi {data_oggi_it}", 4)
    fonti_basket_lba = cerca_notizie_tavily(f"basket Serie A LBA risultati classifica prossime gare oggi {data_oggi_it}", 4)
    fonti_eurolega = cerca_notizie_tavily(f"Eurolega basket risultati classifica prossime partite oggi {data_oggi_it}", 4)
    fonti_tennis = cerca_notizie_tavily(f"tennis ATP WTA risultati classifica tornei oggi {data_oggi_it}", 4)
    fonti_ciclismo = cerca_notizie_tavily(f"ciclismo risultati classifica prossime gare oggi {data_oggi_it}", 4)
    fonti_motogp = cerca_notizie_tavily(f"MotoGP risultati classifica prossima gara oggi {data_oggi_it}", 4)
    fonti_sci = cerca_notizie_tavily(f"sci alpino Coppa del Mondo risultati classifica prossime gare oggi {data_oggi_it}", 4)
    fonti_biathlon = cerca_notizie_tavily(f"biathlon Coppa del Mondo risultati classifica prossime gare oggi {data_oggi_it}", 4)
    fonti_nuoto = cerca_notizie_tavily(f"nuoto risultati classifiche prossime gare oggi {data_oggi_it}", 4)
    fonti_atletica = cerca_notizie_tavily(f"atletica leggera risultati classifiche prossime gare oggi {data_oggi_it}", 4)
    fonti_guida_tv = cerca_notizie_tavily(f"diretta tv sport oggi {data_oggi_it} calcio basket tennis motori sci", 4)
    fonti_almanacco = cerca_notizie_tavily(f"santo del giorno oroscopo oggi {data_oggi_it}", 4)

    serie_a_dati = estrai_dati_competizione("SA", includi_marcatori=True)
    champions_dati = estrai_dati_competizione("CL", includi_marcatori=False)
    f1_dati = get_f1_dati()

    ai_contenuti = genera_contenuti_ai(
        data_oggi_it,
        fonti_sport, fonti_juve, fonti_nazionale, fonti_coppe,
        fonti_serie_b, fonti_serie_c, fonti_reggina,
        fonti_basket_lba, fonti_eurolega, fonti_tennis, fonti_ciclismo, fonti_motogp,
        fonti_sci, fonti_biathlon, fonti_nuoto, fonti_atletica,
        fonti_guida_tv, fonti_almanacco
    )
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
    print("Giornale aggiornato con tutte le revisioni richieste!")


if __name__ == "__main__":
    main()
