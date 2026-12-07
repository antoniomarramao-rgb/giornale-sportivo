import os
import json
import datetime
import requests
from tavily import TavilyClient
from google import genai

GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
TAVILY_KEY = os.environ.get("TAVILY_API_KEY")
TMDB_KEY = os.environ.get("TMDB_API_KEY")

tavily = TavilyClient(api_key=TAVILY_KEY)
client = genai.Client(api_key=GEMINI_KEY)

def get_meteo():
    # Coordinate Milano/Trezzano (modificabili a piacimento)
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
    headers = {"accept": "application/json"}
    base = "https://api.themoviedb.org/3"
    dati = {"serie_tv": [], "film_streaming": [], "film_cinema": []}
    try:
        # Serie TV popolari in Italia
        r_tv = requests.get(f"{base}/tv/on_the_air?api_key={TMDB_KEY}&language=it-IT&region=IT", headers=headers, timeout=10).json()
        for item in r_tv.get("results", [])[:8]:
            dati["serie_tv"].append({
                "titolo": item.get("name"),
                "voto": round(item.get("vote_average", 0), 1),
                "data": item.get("first_air_date", ""),
                "trama": item.get("overview", "")[:180] + "..."
            })
        # Film al cinema in Italia
        r_cin = requests.get(f"{base}/movie/now_playing?api_key={TMDB_KEY}&language=it-IT&region=IT", headers=headers, timeout=10).json()
        for item in r_cin.get("results", [])[:8]:
            dati["film_cinema"].append({
                "titolo": item.get("title"),
                "voto": round(item.get("vote_average", 0), 1),
                "data": item.get("release_date", ""),
                "trama": item.get("overview", "")[:180] + "..."
            })
        # Film popolari (streaming/home)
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

def cerca_notizie_tavily(query, max_results=5):
    try:
        res = tavily.search(query=query, search_depth="basic", max_results=max_results, include_answer=False)
        testi = []
        for r in res.get("results", []):
            testi.append(f"- {r.get('title')}: {r.get('content')}")
        return "\n".join(testi)
    except Exception as e:
        print(f"Errore Tavily su '{query}':", e)
        return ""

def genera_articoli_ai(fonti_sport, fonti_juve, fonti_nazionale):
    prompt = f"""
Sei il caporedattore di un quotidiano sportivo italiano stile Gazzetta/Tuttosport.
Usa SOLO le seguenti notizie raccolte oggi per scrivere testi giornalistici asciutti, concreti e ben strutturati in formato JSON puro (senza markdown ```json).

FONTI SPORT GENERALE:
{fonti_sport}

FONTI JUVENTUS:
{fonti_juve}

FONTI NAZIONALE ITALIANA:
{fonti_nazionale}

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
  }}
}}
"""
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )
        raw = response.text.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(raw)
    except Exception as e:
        print("Errore Gemini:", e)
        return {
            "prima_pagina": {"titolo_principale": "Aggiornamento in corso", "occhiello": "", "editoriale": fonti_sport[:400], "spalla": []},
            "juventus": {"titolo": "Ultime Juventus", "articolo": fonti_juve[:400], "indiscrezioni": []},
            "nazionale": {"titolo": "Ultime Nazionale", "articolo": fonti_nazionale[:400]}
        }

def main():
    oggi = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    fonti_sport = cerca_notizie_tavily("ultime notizie sport oggi calcio serie a tennis formula 1 motogp italia", 6)
    fonti_juve = cerca_notizie_tavily("Juventus ultime notizie infortuni probabili formazioni calciomercato oggi", 5)
    fonti_nazionale = cerca_notizie_tavily("Nazionale italiana calcio ultime notizie convocati partite oggi", 4)

    ai_contenuti = genera_articoli_ai(fonti_sport, fonti_juve, fonti_nazionale)
    intrattenimento = get_tmdb_intrattenimento()
    meteo = get_meteo()

    output = {
        "aggiornamento": oggi,
        "meteo": meteo,
        "ai": ai_contenuti,
        "intrattenimento": intrattenimento
    }

    os.makedirs("docs", exist_ok=True)
    with open("docs/dati_giornale.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("Giornale generato con successo!")

if __name__ == "__main__":
    main()
  
