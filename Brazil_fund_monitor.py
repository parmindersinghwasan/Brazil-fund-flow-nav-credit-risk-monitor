from selenium import webdriver
from selenium.webdriver.edge.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import os
import time
import shutil
import ctypes
from datetime import datetime
from dateutil.relativedelta import relativedelta
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import pyautogui

try:
    import pyperclip
    CLIPBOARD_AVAILABLE = True
except ImportError:
    CLIPBOARD_AVAILABLE = False

# ==============================================================================
# SETTINGS
# ==============================================================================

EDGE_DRIVER_PATH = r""  # Add your msedgedriver.exe path here if needed

BRAZIL_PAGE_URL = "https://dados.cvm.gov.br/dataset/fi-doc-inf_diario"

FINAL_SAVE_FOLDER = r""  # Add your output folder path here

# Confirmed Save As coordinates
SAVE_AS_X = 1509
SAVE_AS_Y = 308

# Illustrative breach thresholds (as % of Net Asset Value)
REDEMPTION_BREACH_PCT = 5.0     # Flag if daily redemption > 5% of NAV
SUBSCRIPTION_BREACH_PCT = 10.0  # Flag if daily subscription > 10% of NAV

# ==============================================================================
# PORTUGUESE MONTHS
# ==============================================================================

MONTH_PORTUGUESE = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Março",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}

# ==============================================================================
# BASIC FUNCTIONS
# ==============================================================================

def clean_text(value):
    if value is None:
        return ""

    value = str(value)
    value = value.replace("\n", " ")
    value = value.replace("\r", " ")
    value = " ".join(value.split())

    return value.strip()


def paste_text(value):
    if CLIPBOARD_AVAILABLE:
        pyperclip.copy(value)
        time.sleep(0.3)
        pyautogui.hotkey("ctrl", "v")
    else:
        pyautogui.write(value, interval=0.001)


def get_previous_two_months_portuguese():
    today = datetime.today()

    print("CURRENT DATE:", today.strftime("%d-%b-%Y"))

    target_months = []

    for month_back in [1, 2]:
        target_date = today - relativedelta(months=month_back)

        month_name = MONTH_PORTUGUESE[target_date.month]
        year_value = target_date.year

        month_text = f"{month_name}/{year_value}"
        target_months.append(month_text)

    return target_months


def get_required_zip_paths(save_folder):
    """Return absolute ZIP paths for the two most recently completed months."""
    today = datetime.today()
    target_dates = [today - relativedelta(months=m) for m in [1, 2]]
    return [
        os.path.join(save_folder, f"inf_diario_fi_{target_date.year}{target_date.month:02d}.zip")
        for target_date in target_dates
    ]


def prepare_output_folder():
    if not FINAL_SAVE_FOLDER or not os.path.exists(FINAL_SAVE_FOLDER):
        raise Exception("Output folder is not accessible: " + FINAL_SAVE_FOLDER)

    print("OUTPUT FOLDER FOUND:")
    print(FINAL_SAVE_FOLDER)


def start_edge():
    edge_options = Options()

    prefs = {
        "download.prompt_for_download": True,
        "download.default_directory": FINAL_SAVE_FOLDER,
        "download.directory_upgrade": True,
        "download_restrictions": 0,
        "safebrowsing.enabled": True,
        "profile.default_content_settings.popups": 0,
        "profile.default_content_setting_values.automatic_downloads": 1,
    }

    edge_options.add_experimental_option("prefs", prefs)
    edge_options.add_argument("--disable-popup-blocking")

    if EDGE_DRIVER_PATH and os.path.exists(EDGE_DRIVER_PATH):
        service = Service(EDGE_DRIVER_PATH)
        driver = webdriver.Edge(service=service, options=edge_options)
    else:
        print("EDGE DRIVER NOT FOUND AT CONFIGURED PATH. USING SELENIUM MANAGER FALLBACK.")
        driver = webdriver.Edge(options=edge_options)
    driver.maximize_window()

    wait = WebDriverWait(driver, 30)

    return driver, wait


def wait_for_page_ready(driver, timeout=60):
    WebDriverWait(driver, timeout).until(
        lambda d: d.execute_script("return document.readyState") == "complete"
    )


def describe_web_element(driver, element):
    try:
        return driver.execute_script(
            """
            const rect = arguments[0].getBoundingClientRect();
            return {
                x: Math.round(rect.left + rect.width / 2),
                y: Math.round(rect.top + rect.height / 2),
                width: Math.round(rect.width),
                height: Math.round(rect.height),
                text: (arguments[0].innerText || arguments[0].textContent || '').trim(),
                tag: arguments[0].tagName,
                href: arguments[0].href || ''
            };
            """,
            element,
        )
    except Exception as exc:
        return {"error": str(exc)}


def highlight_web_element(driver, element):
    try:
        driver.execute_script(
            """
            const el = arguments[0];
            const previousOutline = el.style.outline;
            const previousBackground = el.style.backgroundColor;

            el.style.outline = '4px solid red';
            el.style.backgroundColor = 'rgba(255, 0, 0, 0.15)';

            setTimeout(() => {
                el.style.outline = previousOutline;
                el.style.backgroundColor = previousBackground;
            }, 1500);
            """,
            element,
        )
    except Exception:
        pass


def click_js(driver, element, click_label="WEB CLICK"):
    driver.execute_script(
        "arguments[0].scrollIntoView({block:'center'});",
        element
    )

    info = describe_web_element(driver, element)
    print(click_label, "TARGET:", info)

    highlight_web_element(driver, element)

    time.sleep(1)

    driver.execute_script("arguments[0].click();", element)


def wait_for_resource_page_after_click(driver, previous_url, previous_handles, timeout=30):
    end_time = time.time() + timeout

    while time.time() < end_time:
        current_handles = driver.window_handles

        if len(current_handles) > len(previous_handles):
            new_handle = [h for h in current_handles if h not in previous_handles][0]
            driver.switch_to.window(new_handle)

        current_url = driver.current_url

        if current_url != previous_url and current_url not in ["", "about:blank"]:
            wait_for_page_ready(driver)
            print("RESOURCE PAGE LOADED:")
            print(current_url)
            return current_url

        time.sleep(0.5)

    raise Exception("Timed out waiting for resource page.")


# ==============================================================================
# WEB PAGE FUNCTIONS
# ==============================================================================

def scroll_to_dados_e_recursos(driver, wait):
    print("SCROLLING TO DADOS E RECURSOS...")

    dados = wait.until(
        EC.presence_of_element_located(
            (By.XPATH, "//*[contains(normalize-space(.), 'Dados e recursos')]")
        )
    )

    driver.execute_script(
        "arguments[0].scrollIntoView({block:'start'});",
        dados
    )

    time.sleep(2)

    print("REACHED DADOS E RECURSOS")


def find_exact_month_row(driver, month_text):
    print("LOOKING FOR EXACT MONTH ROW:", month_text)

    row_xpaths = [
        f"//li[contains(@class,'resource-item') and .//*[contains(normalize-space(.), '{month_text}')]]",
        f"//li[.//*[contains(normalize-space(.), '{month_text}')]]",
        f"//*[contains(normalize-space(.), '{month_text}')]/ancestor::li[1]",
    ]

    for xpath in row_xpaths:
        rows = driver.find_elements(By.XPATH, xpath)

        print("ROWS FOUND USING XPATH:", len(rows))

        for row in rows:
            try:
                if row.is_displayed():
                    row_text = clean_text(row.text)

                    if month_text in row_text:
                        print("EXACT MONTH ROW FOUND:")
                        print(row_text[:400])
                        return row
            except Exception:
                pass

    raise Exception("Could not find exact row for month: " + month_text)


def click_explorar_for_exact_month(driver, month_text):
    row = find_exact_month_row(driver, month_text)

    print("CLICKING EXPLORAR ONLY FOR:", month_text)

    explorar_xpaths = [
        ".//*[self::a or self::button][contains(normalize-space(.), 'Explorar')]",
        ".//*[contains(normalize-space(.), 'Explorar')]",
    ]

    for xpath in explorar_xpaths:
        buttons = row.find_elements(By.XPATH, xpath)

        visible_buttons = []

        for button in buttons:
            try:
                if button.is_displayed() and button.is_enabled():
                    visible_buttons.append(button)
            except Exception:
                pass

        print("EXPLORAR BUTTONS FOUND IN THIS ROW:", len(visible_buttons))

        if visible_buttons:
            click_js(driver, visible_buttons[0], click_label="CLICK EXPLORAR")
            print("CLICKED EXPLORAR FOR:", month_text)
            time.sleep(2)
            return True

    raise Exception("Could not click Explorar for month: " + month_text)


def click_second_dropdown_option(driver):
    print("CLICKING 2ND OPTION FROM EXPLORAR POPUP...")

    time.sleep(1)

    dropdown_xpaths = [
        "//ul[contains(@class,'dropdown-menu')]//a",
        "//*[contains(@class,'dropdown-menu')]//*[self::a or self::button]",
        "//*[contains(@class,'btn-group') or contains(@class,'dropdown')]//ul//a",
    ]

    visible_options = []
    end_time = time.time() + 15

    while time.time() < end_time and len(visible_options) < 2:
        visible_options = []

        for xpath in dropdown_xpaths:
            options = driver.find_elements(By.XPATH, xpath)

            for option in options:
                try:
                    if option.is_displayed() and option.is_enabled():
                        if option not in visible_options:
                            visible_options.append(option)
                except Exception:
                    pass

            if len(visible_options) >= 2:
                break

        if len(visible_options) < 2:
            time.sleep(0.5)

    print("VISIBLE DROPDOWN OPTIONS FOUND:", len(visible_options))

    for i, option in enumerate(visible_options, start=1):
        try:
            print("OPTION", i, ":", clean_text(option.text))
            print("HREF", i, ":", option.get_attribute("href"))
        except Exception:
            pass

    if len(visible_options) < 2:
        raise Exception("Second dropdown option not found.")

    second_option = visible_options[1]
    option_href = second_option.get_attribute("href")

    print("CLICKING 2ND OPTION:")
    print(clean_text(second_option.text))

    if option_href:
        print("2ND OPTION URL:")
        print(option_href)

    previous_url = driver.current_url
    previous_handles = list(driver.window_handles)

    click_js(driver, second_option, click_label="CLICK IR PARA RECURSO")

    print("CLICKED 2ND OPTION")

    resolved_url = None

    try:
        resolved_url = wait_for_resource_page_after_click(driver, previous_url, previous_handles)
    except Exception:
        pass

    # Prefer direct ZIP href when available; this is more reliable than edge://downloads-hub.
    if option_href and ".zip" in option_href.lower():
        print("USING DIRECT ZIP HREF FROM DROPDOWN OPTION.")
        return option_href

    if resolved_url:
        return resolved_url

    if option_href:
        print("RESOURCE PAGE NOT CONFIRMED. USING HREF.")
        return option_href

    raise Exception("Could not resolve resource URL from second dropdown option.")


def click_zip_link_on_resource_page(driver):
    print("LOOKING FOR ZIP LINK ON RESOURCE PAGE...")

    wait_for_page_ready(driver)

    zip_xpaths = [
        "//a[contains(translate(@href, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '.zip')]",
        "//a[contains(normalize-space(.), '.zip')]",
        "//a[contains(normalize-space(.), 'Download')]",
        "//a[contains(normalize-space(.), 'Baixar')]",
    ]

    for xpath in zip_xpaths:
        links = driver.find_elements(By.XPATH, xpath)

        for link in links:
            try:
                if link.is_displayed() and link.is_enabled():
                    link_href = (link.get_attribute("href") or "").strip()

                    print("CLICKING DOWNLOAD LINK:")
                    print("TEXT:", clean_text(link.text))
                    print("HREF:", link_href)

                    if link_href and ".zip" in link_href.lower():
                        print("DIRECT ZIP HREF FOUND ON RESOURCE PAGE.")
                        return link_href

                    click_js(driver, link, click_label="CLICK ZIP DOWNLOAD LINK")
                    return None
            except Exception:
                pass

    raise Exception("Could not find ZIP download link.")


# ==============================================================================
# SAVE AS FUNCTIONS USING FIXED COORDINATES
# ==============================================================================

def click_save_as_from_edge_popup():
    print("")
    print("WAITING FOR EDGE DOWNLOAD POPUP TO APPEAR...")
    time.sleep(3)

    print("CLICKING SAVE AS USING FIXED COORDINATES")
    print("X axis =", SAVE_AS_X)
    print("Y axis =", SAVE_AS_Y)

    pyautogui.moveTo(SAVE_AS_X, SAVE_AS_Y, duration=0.5)

    time.sleep(0.5)

    pyautogui.click()

    print("SAVE AS CLICKED")

    time.sleep(3)


def get_foreground_window_title():
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""

    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""

    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return (buffer.value or "").strip()


def wait_for_save_as_dialog(timeout_seconds=15):
    print("WAITING FOR SAVE AS DIALOG TO BE IN FOCUS...")
    end_time = time.time() + timeout_seconds

    # Match common dialog titles in English/Portuguese to avoid typing into browser.
    expected_keywords = ["save as", "salvar como"]

    while time.time() < end_time:
        current_title = get_foreground_window_title().lower()

        if any(keyword in current_title for keyword in expected_keywords):
            print("SAVE AS DIALOG DETECTED:", current_title)
            return True

        time.sleep(0.25)

    print("SAVE AS DIALOG NOT DETECTED WITHIN TIMEOUT.")
    return False


def save_file_in_save_as_window(download_folder):
    print("")
    print("NOW HANDLING WINDOWS SAVE AS DIALOG...")
    print("TARGET FOLDER:")
    print(download_folder)

    time.sleep(2)

    print("SETTING ADDRESS BAR PATH...")
    pyautogui.hotkey("alt", "d")
    time.sleep(1)

    paste_text(download_folder)
    time.sleep(1)

    pyautogui.press("enter")
    time.sleep(3)

    print("PRESSING ALT + S TO SAVE...")
    pyautogui.hotkey("alt", "s")
    time.sleep(3)

    print("IF CONFIRM REPLACE WINDOW APPEARS, PRESSING ENTER FALLBACK...")
    time.sleep(1)

    pyautogui.press("enter")
    time.sleep(2)

    print("SAVE ATTEMPT COMPLETED.")
    time.sleep(5)


def handle_download_popup_and_save(download_folder):
    click_save_as_from_edge_popup()

    dialog_detected = wait_for_save_as_dialog(timeout_seconds=12)

    if not dialog_detected:
        print("SAVE AS DIALOG NOT CONFIRMED. RETRYING SAVE AS CLICK...")
        click_save_as_from_edge_popup()
        dialog_detected = wait_for_save_as_dialog(timeout_seconds=12)

    if not dialog_detected:
        print("WARNING: SAVE AS DIALOG TITLE STILL NOT DETECTED.")
        print("PROCEEDING WITH BEST-EFFORT PATH ENTRY ANYWAY.")

    save_file_in_save_as_window(download_folder)
    return download_folder


def download_zip_direct(zip_url, download_folder):
    parsed = urlsplit(zip_url)
    file_name = os.path.basename(parsed.path)

    if not file_name.lower().endswith(".zip"):
        raise Exception("Direct URL is not a ZIP file: " + zip_url)

    final_path = os.path.join(download_folder, file_name)

    print("DIRECT DOWNLOAD START:")
    print(zip_url)
    print("SAVING TO:")
    print(final_path)

    request = Request(zip_url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=120) as response, open(final_path, "wb") as output_file:
        shutil.copyfileobj(response, output_file)

    file_size = os.path.getsize(final_path)
    print(f"DIRECT DOWNLOAD COMPLETE: {file_name} ({file_size} bytes)")

    return final_path


# ==============================================================================
# ONE MONTH PROCESS
# ==============================================================================

def download_one_month(driver, wait, month_text):
    print("")
    print("============================================================")
    print("STARTING MONTH:", month_text)
    print("============================================================")

    driver.get(BRAZIL_PAGE_URL)

    time.sleep(8)

    scroll_to_dados_e_recursos(driver, wait)

    click_explorar_for_exact_month(driver, month_text)

    resource_url = click_second_dropdown_option(driver)

    print("RESOURCE URL OR HREF:")
    print(resource_url)

    lower_resource_url = (resource_url or "").lower()

    if ".zip" in lower_resource_url:
        print("DIRECT ZIP URL FOUND. DOWNLOADING WITHOUT SAVE-AS POPUP...")
        try:
            final_file = download_zip_direct(resource_url, FINAL_SAVE_FOLDER)
            print("COMPLETED MONTH:", month_text)
            time.sleep(2)
            return final_file
        except Exception as exc:
            print("DIRECT DOWNLOAD FAILED. FALLING BACK TO EDGE SAVE-AS FLOW...")
            print(str(exc))
    elif lower_resource_url.startswith("edge://downloads-hub"):
        print("DOWNLOAD HUB URL FOUND. ASSUMING DOWNLOAD POPUP IS OPEN.")
    else:
        zip_href = click_zip_link_on_resource_page(driver)
        if zip_href:
            print("DOWNLOADING ZIP USING RESOURCE PAGE HREF...")
            try:
                final_file = download_zip_direct(zip_href, FINAL_SAVE_FOLDER)
                print("COMPLETED MONTH:", month_text)
                time.sleep(2)
                return final_file
            except Exception as exc:
                print("DIRECT DOWNLOAD FROM RESOURCE PAGE FAILED. FALLING BACK TO EDGE SAVE-AS FLOW...")
                print(str(exc))

    final_file = handle_download_popup_and_save(FINAL_SAVE_FOLDER)

    print("COMPLETED MONTH:", month_text)
    time.sleep(5)

    return final_file


# ==============================================================================
# POST-DOWNLOAD PROCESSING
# ==============================================================================

def process_zip_files_to_excel(save_folder):
    import zipfile
    import glob
    import calendar
    from datetime import date, timedelta
    import pandas as pd
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Border, Side, Font, PatternFill
    from openpyxl.utils import get_column_letter

    # English translations for CVM column headers.
    ENGLISH_HEADERS = {
        "TP_FUNDO_CLASSE": "Fund Class Type",
        "CNPJ_FUNDO_CLASSE": "Fund Class CNPJ",
        "DENOM_SOCIAL": "Corporate Name",
        "DT_COMPTC": "Accounting Date",
        "VL_TOTAL": "Total Value",
        "VL_QUOTA": "Quota Value",
        "VL_PATRIM_LIQ": "Net Asset Value",
        "CAPTC_DIA": "Daily Subscription",
        "RESG_DIA": "Daily Redemption",
        "NR_COTST": "Number of Shareholders",
        "Subscription_Flag": "Subscription Flag",
        "Redemption_Flag": "Redemption Flag",
        "Activity_Status": "Activity Status",
        "Breach_Flag": "Breach Flag",
    }

    def _last_working_day(year, month):
        last_day = calendar.monthrange(year, month)[1]
        d = date(year, month, last_day)
        while d.weekday() >= 5:  # 5=Sat, 6=Sun
            d -= timedelta(days=1)
        return d

    def _auto_format_sheet(ws):
        thin = Side(style="thin")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        center = Alignment(horizontal="center", vertical="center")
        header_fill = PatternFill("solid", fgColor="1F4E79")
        header_font = Font(color="FFFFFF", bold=True)
        sub_fill = PatternFill("solid", fgColor="2E75B6")
        sub_font = Font(color="FFFFFF", bold=True)

        col_widths = {}
        for row_idx, row in enumerate(ws.iter_rows(), start=1):
            for cell in row:
                cell.alignment = center
                cell.border = border
                if row_idx == 1:
                    cell.fill = header_fill
                    cell.font = header_font
                elif row_idx == 2:
                    cell.fill = sub_fill
                    cell.font = sub_font
                val = str(cell.value) if cell.value is not None else ""
                col_widths[cell.column] = max(col_widths.get(cell.column, 0), len(val) + 4)

        for col, width in col_widths.items():
            ws.column_dimensions[get_column_letter(col)].width = min(width, 50)

    print("")
    print("============================================================")
    print("POST-DOWNLOAD PROCESSING STARTED")
    print("============================================================")

    today = datetime.today()
    target_dates = [today - relativedelta(months=m) for m in [1, 2]]

    all_dfs = []
    missing_month_files = []

    for target_date in target_dates:
        year = target_date.year
        month = target_date.month
        last_work_day = _last_working_day(year, month)

        zip_pattern = os.path.join(save_folder, f"inf_diario_fi_{year}{month:02d}.zip")
        matches = glob.glob(zip_pattern)

        if not matches:
            print(f"ZIP NOT FOUND: {zip_pattern}")
            missing_month_files.append(os.path.basename(zip_pattern))
            continue

        zip_path = matches[0]
        print(f"PROCESSING: {zip_path}")
        print(f"  LAST WORKING DAY: {last_work_day}")

        month_dfs = []
        with zipfile.ZipFile(zip_path, "r") as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            for csv_name in csv_names:
                print(f"  READING: {csv_name}")
                with zf.open(csv_name) as f:
                    try:
                        df = pd.read_csv(f, sep=";", encoding="latin1", low_memory=False)
                        month_dfs.append(df)
                    except Exception as exc:
                        print(f"  READ ERROR: {exc}")

        if not month_dfs:
            print(f"  NO DATA IN ZIP: {zip_path}")
            continue

        combined = pd.concat(month_dfs, ignore_index=True)

        if "DT_COMPTC" not in combined.columns:
            print(f"  DT_COMPTC COLUMN MISSING. COLUMNS: {list(combined.columns)[:10]}")
            continue

        combined["DT_COMPTC"] = pd.to_datetime(combined["DT_COMPTC"], errors="coerce").dt.date
        filtered = combined[combined["DT_COMPTC"] == last_work_day].copy()
        print(f"  ROWS KEPT ({last_work_day}): {len(filtered)}")
        all_dfs.append(filtered)

    if missing_month_files:
        print("MISSING REQUIRED MONTH ZIP FILE(S). ABORTING REPORT.")
        for missing_file in missing_month_files:
            print("  -", missing_file)
        return

    if not all_dfs:
        print("NO DATA TO MERGE. PROCESSING ABORTED.")
        return

    master = pd.concat(all_dfs, ignore_index=True)

    # Sort by CNPJ then date.
    sort_cols = [c for c in ["CNPJ_FUNDO_CLASSE", "DT_COMPTC"] if c in master.columns]
    if sort_cols:
        master.sort_values(sort_cols, inplace=True)

    # Add non-formula Redemption / Subscription & Breach flags
    nav_vals = pd.to_numeric(master.get("VL_PATRIM_LIQ", 0), errors="coerce").fillna(0)
    sub_vals = pd.to_numeric(master.get("CAPTC_DIA", 0), errors="coerce").fillna(0)
    red_vals = pd.to_numeric(master.get("RESG_DIA", 0), errors="coerce").fillna(0)

    master["Subscription_Flag"] = ["YES" if v > 0 else ("DATA_ERROR" if v < 0 else "NO") for v in sub_vals]
    master["Redemption_Flag"] = ["YES" if v > 0 else ("DATA_ERROR" if v < 0 else "NO") for v in red_vals]

    def _activity_label(s, r):
        if s < 0 or r < 0:
            return "DATA_ERROR"
        if s > 0 and r > 0:
            return "BOTH"
        if s > 0:
            return "SUBSCRIPTION_ONLY"
        if r > 0:
            return "REDEMPTION_ONLY"
        return "NO_ACTIVITY"

    def _breach_label(s, r, nav):
        if s < 0 or r < 0 or nav < 0:
            return "DATA_ERROR"
        if nav == 0:
            return "NO_NAV"
        red_pct = (r / nav) * 100
        sub_pct = (s / nav) * 100
        if red_pct > REDEMPTION_BREACH_PCT and sub_pct > SUBSCRIPTION_BREACH_PCT:
            return "BOTH_BREACH"
        if red_pct > REDEMPTION_BREACH_PCT:
            return "REDEMPTION_BREACH"
        if sub_pct > SUBSCRIPTION_BREACH_PCT:
            return "SUBSCRIPTION_BREACH"
        return "OK"

    master["Activity_Status"] = [_activity_label(s, r) for s, r in zip(sub_vals, red_vals)]
    master["Breach_Flag"] = [_breach_label(s, r, n) for s, r, n in zip(sub_vals, red_vals, nav_vals)]

    print(f"TOTAL MERGED ROWS: {len(master)}")

    output_path = os.path.join(save_folder, "Brazil_CVM_Last_Day_Merged.xlsx")

    tab_col = "TP_FUNDO_CLASSE"
    if tab_col in master.columns:
        tab_values = master[tab_col].fillna("UNKNOWN").unique()
    else:
        tab_values = ["ALL"]

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for tab_val in sorted(tab_values):
            if tab_col in master.columns:
                tab_df = master[master[tab_col].fillna("UNKNOWN") == tab_val].copy()
            else:
                tab_df = master.copy()

            # Build English header row matching column order.
            english_row = [ENGLISH_HEADERS.get(c, c) for c in tab_df.columns]

            # Strip characters Excel forbids in sheet names: [ ] : * ? / \
            import re as _re
            sheet_name = _re.sub(r'[\/*?:\[\]]', '_', str(tab_val))[:31]
            tab_df.to_excel(writer, sheet_name=sheet_name, index=False, startrow=0)

            ws = writer.sheets[sheet_name]

            # Insert English sub-header as row 2 (shift existing data down first).
            ws.insert_rows(2)
            for col_idx, eng in enumerate(english_row, start=1):
                ws.cell(row=2, column=col_idx, value=eng)

            _auto_format_sheet(ws)
            print(f"  TAB WRITTEN: {sheet_name} ({len(tab_df)} rows)")

    print(f"SAVED: {output_path}")

    # Hide all sheets except "CLASSES - FIF"
    wb = load_workbook(output_path)
    for sheet_name in wb.sheetnames:
        if sheet_name == "CLASSES - FIF":
            wb[sheet_name].sheet_state = "visible"
        else:
            wb[sheet_name].sheet_state = "hidden"

    # Set "CLASSES - FIF" as the active sheet
    if "CLASSES - FIF" in wb.sheetnames:
        wb.active = wb["CLASSES - FIF"]

    wb.save(output_path)
    print("SHEET VISIBILITY: 'CLASSES - FIF' visible, all others hidden")
    print("============================================================")


# ==============================================================================
# MAIN
# ==============================================================================

def main():
    prepare_output_folder()

    target_months = get_previous_two_months_portuguese()
    required_zip_paths = get_required_zip_paths(FINAL_SAVE_FOLDER)

    print("")
    print("TARGET MONTHS TO DOWNLOAD:")

    for month in target_months:
        print(month)

    downloaded_files = []
    failed_month = None

    try:
        for month_index, month_text in enumerate(target_months):
            driver = None
            wait = None
            expected_zip_path = required_zip_paths[month_index]

            print("")
            print("============================================================")
            print("NEXT MONTH TO PROCESS =", month_text)
            print("EXPECTED ZIP PATH =", expected_zip_path)
            print("============================================================")

            if month_index > 0:
                print("REFRESHING BROWSER SESSION FOR NEXT MONTH...")

            try:
                driver, wait = start_edge()
                download_one_month(driver, wait, month_text)

                if not os.path.exists(expected_zip_path):
                    raise FileNotFoundError("Expected ZIP not found after download: " + expected_zip_path)

                downloaded_files.append(expected_zip_path)
                print("ZIP CONFIRMED:", expected_zip_path)

            except Exception as exc:
                print("")
                print("FAILED FOR MONTH:", month_text)
                print(str(exc))
                print("STOPPING PROCESS. NEXT MONTH WILL NOT START UNTIL THIS MONTH IS DOWNLOADED.")
                failed_month = month_text
                break

            finally:
                try:
                    if driver:
                        driver.quit()
                except Exception:
                    pass

        print("")
        print("============================================================")
        print("PROCESS COMPLETED")
        print("FILES DOWNLOADED AND CONFIRMED:")

        for file_path in downloaded_files:
            print(file_path)

        print("============================================================")

        if failed_month:
            print("")
            print("PROCESS STOPPED ON FAILED MONTH:", failed_month)
            return

        missing_zip_paths = [zip_path for zip_path in required_zip_paths if not os.path.exists(zip_path)]

        if missing_zip_paths:
            print("")
            print("MISSING REQUIRED MONTH ZIP FILE(S) AFTER DOWNLOAD. EXCEL SKIPPED.")
            for missing_zip_path in missing_zip_paths:
                print("  -", missing_zip_path)
            return

        process_zip_files_to_excel(FINAL_SAVE_FOLDER)

    except Exception as exc:
        print("MAIN ERROR:")
        print(str(exc))

    finally:
        input("Press Enter to finish...")


if __name__ == "__main__":
    main()
