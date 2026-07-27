import os
import requests
from bs4 import BeautifulSoup
import gspread
from oauth2client.service_account import ServiceAccountCredentials

# --- Wczytywanie bezpiecznych zmiennych środowiskowych ---
# Skrypt pobierze te dane z ustawień GitHuba, dzięki czemu nie ma ich w kodzie.
URL_CITYSTAY = os.environ.get("CITYSTAY_URL")
ID_ARKUSZA = os.environ.get("SPREADSHEET_ID")

if not URL_CITYSTAY or not ID_ARKUSZA:
    raise ValueError("Brak ukrytych zmiennych środowiskowych! Skonfiguruj je w GitHub Secrets.")

# --- 1. KONFIGURACJA GOOGLE SHEETS ---
scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/drive"
]

creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
client = gspread.authorize(creds)

# Otwieranie arkusza po ID pobranym z bezpiecznej zmiennej
sheet = client.open_by_key(ID_ARKUSZA)

# --- 2. POBIERANIE DANYCH ZE STRONY ---
# Używamy bezpiecznego URL
response = requests.get(URL_CITYSTAY)
response.encoding = 'utf-8'

soup = BeautifulSoup(response.text, 'html.parser')

apartments = soup.find_all('h2')
tables = soup.find_all('table')

for i, apartment in enumerate(apartments):
    apt_letter = apartment.text.strip().split('.')[-1].strip()
    table = tables[i]

    print(f"\n--- Przetwarzanie apartamentu {apt_letter} ---")

    try:
        worksheet = sheet.worksheet(apt_letter)
    except gspread.exceptions.WorksheetNotFound:
        print(f"Nie znaleziono zakładki '{apt_letter}'. Tworzę nową...")
        worksheet = sheet.add_worksheet(title=apt_letter, rows="100", cols="10")
        worksheet.append_row(["#", "Check-in", "Checkout", "Nights", "Guest Name (Short)", "Brutto", "Miesiąc", "Rok"])

    # --- 3. WERYFIKACJA DUPLIKATÓW I ZAPIS ---
    existing_records = worksheet.get_all_records(
        expected_headers=["#", "Check-in", "Checkout", "Nights", "Guest Name (Short)", "Brutto"])

    existing_keys = set()
    for row in existing_records:
        key = f"{row.get('Check-in', '')}_{row.get('Checkout', '')}_{row.get('Guest Name (Short)', '')}"
        existing_keys.add(key)

    rows = table.find('tbody').find_all('tr')
    new_rows_to_insert = []

    for tr in rows:
        cols = tr.find_all(['th', 'td'])
        row_data = [col.text.strip() for col in cols]

        if len(row_data) == 6:
            row_id, check_in, checkout, nights, guest_name, brutto = row_data

            try:
                brutto_czyste = brutto.replace(" PLN", "").strip()
                row_data[5] = float(brutto_czyste)
            except ValueError:
                row_data[5] = brutto

            # Dodanie miesiąca i roku
            slownik_miesiecy = {
                "01": "styczeń", "02": "luty", "03": "marzec", "04": "kwiecień",
                "05": "maj", "06": "czerwiec", "07": "lipiec", "08": "sierpień",
                "09": "wrzesień", "10": "październik", "11": "listopad", "12": "grudzień"
            }

            try:
                rok, miesiac_num, dzien = checkout.split("-")
                miesiac_pl = slownik_miesiecy.get(miesiac_num, "")

                row_data.append(miesiac_pl)
                row_data.append(rok)
            except ValueError:
                row_data.append("")
                row_data.append("")

            unique_key = f"{check_in}_{checkout}_{guest_name}"

            if unique_key not in existing_keys:
                new_rows_to_insert.append(row_data)

    if new_rows_to_insert:
        worksheet.append_rows(new_rows_to_insert, value_input_option="USER_ENTERED")
        print(f"Dodano {len(new_rows_to_insert)} nowych rezerwacji do arkusza {apt_letter}.")
    else:
        print(f"Brak nowych rezerwacji dla apartamentu {apt_letter}. Wszystkie dane są aktualne.")

print("\nAktualizacja zakończona pomyślnie.")
