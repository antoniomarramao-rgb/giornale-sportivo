import os
import json
import time
import datetime
import requests
from tavily import TavilyClient
from google import genai

GEMINI_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
TAVILY_KEY = (os.environ.get("TAVILY_API_KEY") or "").strip()
TMDB_KEY = (os.environ.get("TMDB_API_KEY") or "").strip()
FD_KEY = (os.environ.get("FOOTBALL_DATA_KEY") or "").strip()

tavily = TavilyClient(api_key=TAVILY_KEY) if TAVILY_KEY else None
client = genai.Client(api_key=GEMINI_KEY) if GEMINI_KEY else None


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
                "data": item.get("first_air_date", ""),
                "trama": item.get("overview", "")[:180] + "..."
            })
        r_cin = requests.get(f"{base}/movie/now_playing?api_key={TMDB_KEY}&language=it-IT&region=IT", headers=headers, timeout=10).json()
        for item in r_cin.get("results", [])[:8]:
            dati["film_cinema"].append({
                "titolo": item.get("title"),
                "voto": round(item.get("vote_average", 0), 1),
                "data": item.get("release_date", ""),
                "trama": item.get("overview", "")[:180] + "..."
            })
        r_pop = requests.get(f"{base}/movie/popular?api_key={TMDB_KEY}&language=it-IT&region=IT", headers=headers, timeout=10).json()
        for item in r_pop.get("results", [])[:8]:
            dati["film_streaming"].append({
                "titolo": item.get("title"),
                "voto": round(item.get("vote_average", 0), 1),
                "data": item.get("release_date", ""),
                "trama": item.get("overview", "")[:180] + "..."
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


def estrai_dati_competizione(codice_comp):
    risultato = {"ultimi_risultati": [], "prossime_partite": [], "classifica": []}

    match_fin = fd_get(f"/competitions/{codice_comp}/matches?status=FINISHED&limit=10")
    for m in reversed((match_fin.get("matches") or [])[-8:]):
        risultato["ultimi_risultati"].append({
            "casa": m["homeTeam"].get("shortName") or m["homeTeam"].get("name"),
            "ospite": m["awayTeam"].get("shortName") or m["awayTeam"].get("name"),
            "gol_casa": (m.get("score") or {}).get("fullTime", {}).get("home"),
            "gol_ospite": (m.get("score") or {}).get("fullTime", {}).get("away"),
            "data": (m.get("utcDate") or "")[:10]
        })

    time.sleep(2)
    match_next = fd_get(f"/competitions/{codice_comp}/matches?status=SCHEDULED&limit=10")
    for m in (match_next.get("matches") or [])[:8]:
        risultato["prossime_partite"].append({
            "casa": m["homeTeam"].get("shortName") or m["homeTeam"].get("name"),
            "ospite": m["awayTeam"].get("shortName") or m["awayTeam"].get("name"),
            "data": (m.get("utcDate") or "")[:16].replace("T", " ")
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

    return risultato


def get_f1_dati():
    dati = {"classifica_piloti": [], "ultima_gara": None, "prossima_gara": None}
    try:
        r_stand = requests.get("https://api.jolpi.ca/ergast/f1/current/driverStandings.json", timeout=10).json()
        lists = (r_stand.get("MRData") or {}).get("StandingsTable", {}).get("StandingsLists", [])
        if lists:
            for d in (lists[0].get("DriverStandings") or [])[:10]:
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
            podio = []
            for res in (race.get("Results") or [])[:3]:
                p = res.get("Driver", {})
                podio.append(f"{res.get('position')}° {p.get('familyName', '')}")
            dati["ultima_gara"] = {
                "nome": race.get("raceName"),
                "data": race.get("date"),
                "podio": " | ".join(podio)
            }
    except Exception as e:
        print("Errore Jolpica F1 last:", e)

    try:
        r_next = requests.get("https://api.jolpi.ca/ergast/f1/current/next.json", timeout=10).json()
        races = (r_next.get("MRData") or {}).get("RaceTable", {}).get("Races", [])
        if races:
            race = races[0]
            dati["prossima_gara"] = {
                "nome": race.get("raceName"),
                "circuito": (race.get("Circuit") or {}).get("circuitName", ""),
                "data": race.get("date")
            }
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
            testi.append(f"- {r.get('title')}: {r.get('content')}")
        return "\n".join(testi)
    except Exception as e:
        print(f"Errore Tavily su '{query}':", e)
        return ""


def genera_articoli_ai(
    fonti_sport, fonti_juve, fonti_nazionale, fonti_coppe_seriea,
    fonti_serie_b, fonti_serie_c, fonti_reggina,
    fonti_basket, fonti_tennis, fonti_ciclismo, fonti_motori,
    fonti_inverno_acqua_atletica, fonti_guida_tv, fonti_almanacco
):
    fallback = {
        "prima_pagina": {
            "titolo_principale": "Edizione Sportiva del Giorno",
            "occhiello": "Primo piano",
            "editoriale": fonti_sport[:500] or "Aggiornamento in corso.",
            "spalla": []
        },
        "juventus": {"titolo": "Pianeta Juventus", "articolo": fonti_juve[:500] or "Aggiornamento in corso.", "indiscrezioni": []},
        "nazionale": {"titolo": "Nazionale Italiana", "articolo": fonti_nazionale[:500] or "Aggiornamento in corso."},
        "coppe_e_formazioni": {
            "serie_a_approfondimento": fonti_coppe_seriea[:450] or "In aggiornamento.",
            "champions_approfondimento": fonti_coppe_seriea[:450] or "In aggiornamento.",
            "europa_league_approfondimento": fonti_coppe_seriea[:450] or "In aggiornamento.",
            "conference_league_approfondimento": fonti_coppe_seriea[:450] or "In aggiornamento."
        },
        "serie_minori_reggina": {
            "serie_b": {"articolo": fonti_serie_b[:500] or "In aggiornamento.", "punti_chiave": []},
            "serie_c": {"articolo": fonti_serie_c[:500] or "In aggiornamento.", "punti_chiave": []},
            "reggina": {"titolo": "Pianeta Reggina", "articolo": fonti_reggina[:500] or "In aggiornamento.", "indiscrezioni": []}
        },
        "sport_principali": {
            "basket_serie_a": {"articolo": fonti_basket[:450] or "In aggiornamento.", "punti": []},
            "eurolega": {"articolo": fonti_basket[:450] or "In aggiornamento.", "punti": []},
            "tennis": {"articolo": fonti_tennis[:450] or "In aggiornamento.", "punti": []},
            "ciclismo": {"articolo": fonti_ciclismo[:450] or "In aggiornamento.", "punti": []},
            "formula_1": {"articolo": fonti_motori[:450] or "In aggiornamento.", "punti": []},
            "motogp": {"articolo": fonti_motori[:450] or "In aggiornamento.", "punti": []}
        },
        "altri_sport": {
            "sci_alpino": {"articolo": fonti_inverno_acqua_atletica[:450] or "In aggiornamento.", "punti": []},
            "biathlon": {"articolo": fonti_inverno_acqua_atletica[:450] or "In aggiornamento.", "punti": []},
            "nuoto": {"articolo": fonti_inverno_acqua_atletica[:450] or "In aggiornamento.", "punti": []},
            "atletica": {"articolo": fonti_inverno_acqua_atletica[:450] or "In aggiornamento.", "punti": []}
        },
        "guida_tv": {
            "sintesi": fonti_guida_tv[:500] or "Palinsesto in aggiornamento.",
            "eventi": []
        },
        "almanacco": {
            "santo_del_giorno": "In aggiornamento",
            "oroscopo": fonti_almanacco[:500] or "In aggiornamento."
        }
    }

    if not client:
        return fallback

    prompt = f"""
Sei il caporedattore di un quotidiano sportivo italiano stile Gazzetta/Tuttosport.
Usa SOLO le seguenti notizie raccolte oggi per scrivere testi giornalistici asciutti, concreti e ben strutturati in formato JSON puro (senza markdown ```json).

FONTI SPORT GENERALE:
{fonti_sport}

FONTI JUVENTUS:
{fonti_juve}

FONTI NAZIONALE ITALIANA:
{fonti_nazionale}

FONTI SERIE A E COPPE EUROPEE:
{fonti_coppe_seriea}

FONTI SERIE B:
{fonti_serie_b}

FONTI SERIE C:
{fonti_serie_c}

FONTI REGGINA:
{fonti_reggina}

FONTI BASKET (SERIE A E EUROLEGA):
{fonti_basket}

FONTI TENNIS:
{fonti_tennis}

FONTI CICLISMO:
{fonti_ciclismo}

FONTI MOTORI (FORMULA 1 E MOTOGP):
{fonti_motori}

FONTI SCI ALPINO, BIATHLON, NUOTO, ATLETICA:
{fonti_inverno_acqua_atletica}

FONTI GUIDA TV SPORT OGGI:
{fonti_guida_tv}

FONTI SANTO DEL GIORNO E OROSCOPO OGGI:
{fonti_almanacco}

Restituisci esattamente questo schema JSON:
{{
  "prima_pagina": {{
    "titolo_principale": "Titolo ad effetto sul fatto sportivo del giorno",
    "occhiello": "Breve sottotitolo di contesto",
    "editoriale": "Articolo di apertura di 120-150 parole",
    "spalla": ["Notizia breve 1", "Notizia breve 2", "Notizia breve 3"]
  }},
  "juventus": {{
    "titolo": "Titolo pagina Juventus",
    "articolo": "Analisi su ultime partite, infortuni, probabili formazioni e mercato (150-200 parole)",
    "indiscrezioni": ["Punto chiave 1", "Punto chiave 2", "Punto chiave 3"]
  }},
  "nazionale": {{
    "titolo": "Titolo pagina Nazionale",
    "articolo": "Ultime novità sugli Azzurri, convocazioni, infortuni e prossime sfide (130-180 parole)"
  }},
  "coppe_e_formazioni": {{
    "serie_a_approfondimento": "Probabili formazioni, infortuni e indiscrezioni dai campi di Serie A (120-160 parole)",
    "champions_approfondimento": "Analisi Champions League: risultati, classifica/tabellone, sorteggi, probabili formazioni e indiscrezioni (120-160 parole)",
    "europa_league_approfondimento": "Analisi Europa League: risultati, classifica/tabellone, sorteggi, probabili formazioni e indiscrezioni (120-160 parole)",
    "conference_league_approfondimento": "Analisi Conference League: risultati, classifica/tabellone, sorteggi, probabili formazioni e indiscrezioni (120-160 parole)"
  }},
  "serie_minori_reggina": {{
    "serie_b": {{
      "articolo": "Sintesi ultimi risultati, testa/coda della classifica, prossime gare e probabili formazioni di Serie B (140-180 parole)",
      "punti_chiave": ["Risultato/Classifica 1", "Prossimo turno 2", "Indiscrezione dai campi 3"]
    }},
    "serie_c": {{
      "articolo": "Sintesi gironi A, B e C di Serie C: ultimi risultati, capoliste, prossime partite e formazioni (140-180 parole)",
      "punti_chiave": ["Girone A", "Girone B", "Girone C"]
    }},
    "reggina": {{
      "titolo": "Titolo dedicato alla Reggina",
      "articolo": "Ultime partite, classifica, prossimo avversario, probabili formazioni e notizie societarie/mercato sulla Reggina (150-200 parole)",
      "indiscrezioni": ["Dal Sant'Agata 1", "Prossima sfida 2", "Classifica/Mercato 3"]
    }}
  }},
  "sport_principali": {{
    "basket_serie_a": {{
      "articolo": "LBA Serie A basket: ultimi risultati, classifica, prossime partite, quintetti/indiscrezioni (120-160 parole)",
      "punti": ["Risultato/Classifica", "Prossimo match", "Indiscrezione"]
    }},
    "eurolega": {{
      "articolo": "Eurolega basket: ultimi risultati, classifica, prossime sfide e indiscrezioni (120-160 parole)",
      "punti": ["Risultato/Classifica", "Prossima sfida", "Indiscrezione"]
    }},
    "tennis": {{
      "articolo": "Tennis ATP/WTA/italiani: risultati recenti, ranking/classifiche, prossimi tornei e indiscrezioni (130-170 parole)",
      "punti": ["Risultato/Ranking", "Prossimo torneo", "Azzurri in campo"]
    }},
    "ciclismo": {{
      "articolo": "Ciclismo: ultime corse/tappe, classifiche, prossimi appuntamenti e indiscrezioni squadre (120-160 parole)",
      "punti": ["Ultima corsa", "Classifica", "Prossimo impegno"]
    }},
    "formula_1": {{
      "articolo": "Formula 1: analisi ultima gara, classifica piloti/costruttori, prossimo GP e indiscrezioni dai box (120-160 parole)",
      "punti": ["Ultima gara", "Mondiale", "Dal paddock F1"]
    }},
    "motogp": {{
      "articolo": "MotoGP: risultati ultima gara, classifica mondiale, prossimo GP, line-up/piloti e indiscrezioni dai box (120-160 parole)",
      "punti": ["Ultima gara", "Mondiale", "Dal paddock MotoGP"]
    }}
  }},
  "altri_sport": {{
    "sci_alpino": {{
      "articolo": "Sci alpino Coppa del Mondo: ultime gare, classifiche, prossime prove e indiscrezioni squadre (110-150 parole)",
      "punti": ["Ultima gara", "Classifica", "Prossima gara"]
    }},
    "biathlon": {{
      "articolo": "Biathlon Coppa del Mondo: ultime gare, classifiche, prossime prove e indiscrezioni atleti (110-150 parole)",
      "punti": ["Ultima gara", "Classifica", "Prossima gara"]
    }},
    "nuoto": {{
      "articolo": "Nuoto: ultimi meeting/campionati, primati/classifiche, prossimi appuntamenti e indiscrezioni (110-150 parole)",
      "punti": ["Ultimi risultati", "Classifiche/Tempi", "Prossimo evento"]
    }},
    "atletica": {{
      "articolo": "Atletica leggera: ultimi meeting/gare, classifiche/prestazioni, prossimi appuntamenti e indiscrezioni (110-150 parole)",
      "punti": ["Ultimi risultati", "Classifiche/Prestazioni", "Prossimo evento"]
    }}
  }},
  "guida_tv": {{
    "sintesi": "Panoramica degli eventi sportivi in TV e streaming oggi (90-130 parole)",
    "eventi": [
      {{"ora": "HH:MM", "evento": "Nome gara o partita", "canale": "Canale o piattaforma (es. Sky, DAZN, Rai, Eurosport)"}}
    ]
  }},
  "almanacco": {{
    "santo_del_giorno": "Nome del santo o dei santi celebrati oggi",
    "oroscopo": "Oroscopo del giorno per i 12 segni zodiacali in forma chiara e scorrevole (150-220 parole)"
  }}
}}
"""
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )
        raw = (response.text or "").strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(raw)
    except Exception as e:
        print("Errore Gemini:", e)
        return fallback


def main():
    oggi = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    fonti_sport = cerca_notizie_tavily("ultime notizie sport oggi calcio serie a tennis formula 1 motogp italia", 5)
    fonti_juve = cerca_notizie_tavily("Juventus ultime notizie infortuni probabili formazioni calciomercato oggi", 5)
    fonti_nazionale = cerca_notizie_tavily("Nazionale italiana calcio ultime notizie convocati partite oggi", 4)
    fonti_coppe_seriea = cerca_notizie_tavily(
        "Serie A Champions League Europa League Conference League probabili formazioni risultati sorteggi oggi",
        6
    )
    fonti_serie_b = cerca_notizie_tavily("Serie B risultati classifica prossime partite probabili formazioni oggi", 5)
    fonti_serie_c = cerca_notizie_tavily("Serie C girone A B C risultati classifica prossime partite oggi", 5)
    fonti_reggina = cerca_notizie_tavily("Reggina calcio ultime notizie risultati classifica prossima partita oggi", 5)
    fonti_basket = cerca_notizie_tavily("basket Serie A LBA Eurolega risultati classifica prossime partite oggi", 5)
    fonti_tennis = cerca_notizie_tavily("tennis ATP WTA Sinner italiani risultati classifica tornei oggi", 5)
    fonti_ciclismo = cerca_notizie_tavily("ciclismo risultati classifica prossime gare squadre oggi", 4)
    fonti_motori = cerca_notizie_tavily("Formula 1 MotoGP risultati classifica prossimo gran premio box oggi", 5)
    fonti_inverno_acqua_atletica = cerca_notizie_tavily(
        "sci alpino biathlon nuoto atletica risultati classifica prossime gare oggi",
        5
    )
    fonti_guida_tv = cerca_notizie_tavily("diretta tv sport oggi calcio basket tennis formula 1 sci sky dazn rai", 5)
    fonti_almanacco = cerca_notizie_tavily("santo del giorno oggi oroscopo del giorno segni zodiacali", 4)

    serie_a_dati = estrai_dati_competizione("SA")
    champions_dati = estrai_dati_competizione("CL")
    europa_dati = {"ultimi_risultati": [], "prossime_partite": [], "classifica": []}
    conference_dati = {"ultimi_risultati": [], "prossime_partite": [], "classifica": []}
    f1_dati = get_f1_dati()

    ai_contenuti = genera_articoli_ai(
        fonti_sport, fonti_juve, fonti_nazionale, fonti_coppe_seriea,
        fonti_serie_b, fonti_serie_c, fonti_reggina,
        fonti_basket, fonti_tennis, fonti_ciclismo, fonti_motori,
        fonti_inverno_acqua_atletica, fonti_guida_tv, fonti_almanacco
    )
    intrattenimento = get_tmdb_intrattenimento()
    meteo = get_meteo()

    output = {
        "aggiornamento": oggi,
        "meteo": meteo,
        "ai": ai_contenuti,
        "calcio": {
            "serie_a": serie_a_dati,
            "champions": champions_dati,
            "europa_league": europa_dati,
            "conference_league": conference_dati
        },
        "f1": f1_dati,
        "intrattenimento": intrattenimento
    }

    os.makedirs("docs", exist_ok=True)
    with open("docs/dati_giornale.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("Giornale completo generato con successo!")


if __name__ == "__main__":
    main()
