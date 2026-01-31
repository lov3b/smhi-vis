import argparse
import io
import requests
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from datetime import datetime, date
from dataclasses import dataclass
from typing import List, Optional

SMHI_API_BASE = "https://opendata-download-metobs.smhi.se/api/version/latest"
PARAMETER_TEMP = 1
TIMEOUT_SHORT = 20
TIMEOUT_LONG = 60


@dataclass
class Args:
    city: str
    date_from: date
    date_to: date
    save_as: str | None

    @staticmethod
    def parse() -> "Args":
        def parse_date(s: str) -> date:
            try:
                return datetime.strptime(s, "%Y-%m-%d").date()
            except ValueError:
                raise argparse.ArgumentTypeError(
                    f"Ogiltigt datum: '{s}'. Använd YYYY-MM-DD."
                )

        parser = argparse.ArgumentParser(
            prog="smhi-vis",
            description="Visualisera temperaturdata från SMHI.",
        )
        parser.add_argument(
            "-c", "--city", type=str, required=True, help="Stad (t.ex. Linköping)"
        )
        parser.add_argument(
            "-f",
            "--from",
            dest="date_from",
            type=parse_date,
            required=True,
            help="Startdatum",
        )
        parser.add_argument(
            "-t",
            "--to",
            dest="date_to",
            type=parse_date,
            required=True,
            help="Slutdatum",
        )
        parser.add_argument(
            "-s",
            "--save-as",
            type=str,
            help="Spara till fil istället för att öppna grafen interaktivt",
        )

        args = parser.parse_args()
        return Args(args.city, args.date_from, args.date_to, args.save_as)


@dataclass
class Station:
    id: str
    name: str
    active: bool


class SmhiFetcher:
    """Hanterar all kommunikation med SMHI:s API."""

    @staticmethod
    def get_stations(parameter_id: int) -> dict:
        url = f"{SMHI_API_BASE}/parameter/{parameter_id}.json"
        response = requests.get(url, timeout=TIMEOUT_SHORT)
        response.raise_for_status()
        return response.json()

    @staticmethod
    def get_data(
        station_id: str,
        parameter_id: int,
        period: str,
    ) -> Optional[requests.Response]:
        """Hämtar data för en specifik period. Returnerar None vid 404."""
        ext = "csv" if period == "corrected-archive" else "json"
        url = f"{SMHI_API_BASE}/parameter/{parameter_id}/station/{station_id}/period/{period}/data.{ext}"

        try:
            response = requests.get(url, timeout=TIMEOUT_LONG)
            if response.status_code == 200:
                return response
            elif response.status_code == 404:
                return None
            response.raise_for_status()
        except requests.RequestException as e:
            print(f"  Varning: Nätverksfel för {station_id} ({period}): {e}")
            return None
        return None


class DataParser:
    """Tolkar rådata från API:t (JSON/CSV) till Pandas DataFrame."""

    @staticmethod
    def parse_json(data: dict) -> pd.DataFrame:
        if not data or "value" not in data:
            return pd.DataFrame()

        return pd.DataFrame(
            {
                "timestamp": datetime.fromtimestamp(item["date"] / 1000),
                "temp": float(item["value"]),
            }
            for item in data["value"]
        )

    @staticmethod
    def parse_csv(csv_content: str) -> pd.DataFrame:
        """Parsar SMHI:s CSV-format genom att hitta header-raden dynamiskt."""
        lines = csv_content.splitlines()
        start_index = next(
            (i for i, line in enumerate(lines) if line.startswith("Datum;")),
            None,
        )

        if start_index is None:
            return pd.DataFrame()

        try:
            df = pd.read_csv(
                io.StringIO(csv_content),
                sep=";",
                skiprows=start_index,
                usecols=[0, 1, 2],
                names=["date_str", "time_str", "temp"],
                dtype={"temp": float},
            )
            # Skapa tidsstämpel
            df["timestamp"] = pd.to_datetime(df["date_str"] + " " + df["time_str"])
            return df[["timestamp", "temp"]]
        except Exception:
            return pd.DataFrame()


class WeatherDataProcessor:
    """Hanterar affärslogik: hämtning, sammanslagning och filtrering."""

    @staticmethod
    def fetch_all_data(stations: List[Station]) -> pd.DataFrame:
        all_dfs = []
        periods = ["corrected-archive", "latest-months"]

        print(f"Hämtar data för {len(stations)} stationer...")

        for station in stations:
            for period in periods:
                response = SmhiFetcher.get_data(station.id, PARAMETER_TEMP, period)
                if not response:
                    continue

                if period == "corrected-archive":
                    df = DataParser.parse_csv(response.content.decode("utf-8"))
                else:
                    df = DataParser.parse_json(response.json())

                if not df.empty:
                    print(f"  -> {station.name} ({period}): {len(df)} mätvärden.")
                    all_dfs.append(df)

        if not all_dfs:
            return pd.DataFrame()

        return pd.concat(all_dfs)

    @staticmethod
    def process_dataframe(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
        if df.empty:
            return df

        df.set_index("timestamp", inplace=True)
        df.sort_index(inplace=True)

        df = df[~df.index.duplicated(keep="last")]

        mask = (df.index.date >= start) & (df.index.date <= end)
        return df.loc[mask]


def find_stations(search_text: str) -> List[Station]:
    try:
        data = SmhiFetcher.get_stations(PARAMETER_TEMP)
    except Exception as e:
        print(f"Kunde inte hämta stationslista: {e}")
        return []

    search_lower = search_text.lower()
    matches = [
        Station(str(s["id"]), s["name"], s["active"])
        for s in data["station"]
        if search_lower in s["name"].lower()
    ]

    matches.sort(key=lambda x: x.active, reverse=True)

    if matches:
        print(f"Hittade {len(matches)} stationer matchande '{search_text}':")
        for s in matches:
            status = "Aktiv" if s.active else "Inaktiv"
            print(f"  - {s.name} (ID: {s.id}) [{status}]")
    else:
        print(f"Inga stationer hittades för '{search_text}'.")

    return matches


class Visualizer:
    @staticmethod
    def plot_daily_stats(df: pd.DataFrame, city_name: str, save_as: str | None):
        if df.empty:
            print("Ingen data att visa.")
            return

        daily = df.resample("D").agg({"temp": ["min", "max", "mean"]})
        daily.columns = ["Min", "Max", "Medel"]
        daily.dropna(inplace=True)

        if daily.empty:
            print("Kunde inte beräkna dygnsstatistik.")
            return

        print("Genererar graf...")
        plt.figure(figsize=(12, 6))

        # Rita grafer
        plt.plot(
            daily.index,
            daily["Medel"],
            label="Dygnsmedel",
            color="#2E8B57",
            linewidth=2,
        )
        plt.fill_between(
            daily.index,
            daily["Min"],
            daily["Max"],
            color="#2E8B57",
            alpha=0.2,
            label="Min-Max",
        )
        plt.axhline(0, color="#4682B4", linestyle="--", linewidth=1.5, label="0°C")

        plt.title(f"Temperaturhistorik: {city_name.capitalize()}", fontsize=14)
        plt.ylabel("Temperatur (°C)", fontsize=12)
        plt.xlabel("Datum", fontsize=12)
        plt.grid(True, linestyle=":", alpha=0.6)
        plt.legend()

        plt.gca().xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
        plt.gcf().autofmt_xdate()

        plt.tight_layout()

        if not save_as:
            print("Visar graf...")
            plt.show()
        else:
            try:
                plt.savefig(save_as)
                print(f"Sparade grafen som {save_as}")
            except Exception as e:
                print(f"ERROR: Kunde inte spara grafen: {e}")


def main():
    args = Args.parse()

    stations = find_stations(args.city)
    if not stations:
        return

    raw_df = WeatherDataProcessor.fetch_all_data(stations)

    clean_df = WeatherDataProcessor.process_dataframe(
        raw_df,
        args.date_from,
        args.date_to,
    )

    print(f"Totalt antal mätpunkter i vald period: {len(clean_df)}")

    Visualizer.plot_daily_stats(clean_df, args.city, args.save_as)


if __name__ == "__main__":
    main()
