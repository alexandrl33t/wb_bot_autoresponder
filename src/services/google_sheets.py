import os
from typing import Optional, Tuple, Dict, Any, List

import gspread
from gspread.exceptions import WorksheetNotFound
from oauth2client.service_account import ServiceAccountCredentials

from src.config import settings

HEADERS = [
    "Артикул продавца",
    "Артикул WB",
    "Дата",
    "Оценка",
    "Отзыв",
    "Ответ",
    "Время ответа",
]

SHEET_FEEDBACKS = "Отзывы"
SHEET_QUESTIONS = "Вопросы"


class GoogleSheetsClient:
    """
    Все взаимодействия со списками — через self.gc (gspread Client),
    созданный из файла с кредами сервисного аккаунта.
    """

    def __init__(self, token_path: str):
        scope = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]
        creds = ServiceAccountCredentials.from_json_keyfile_name(token_path, scope)
        self.gc = gspread.authorize(creds)

    def open_by_key(self, spreadsheet_key: str) -> gspread.Spreadsheet:
        """Открыть таблицу по ключу (spreadsheetId)."""
        return self.gc.open_by_key(spreadsheet_key)

    def create_client_spreadsheet(
        self,
        title: str,
        anyone_can_read: bool = True,
    ) -> Tuple[gspread.Spreadsheet, str, Optional[str]]:
        """
        Создать таблицу через gspread-клиент.
        Возвращает (Spreadsheet, spreadsheet_id, spreadsheet_url).
        """
        sh: gspread.Spreadsheet = self.gc.create(title)
        spreadsheet_id = sh.id
        # у gspread есть удобное свойство url
        spreadsheet_url = getattr(sh, "url", None)

        if anyone_can_read:
            # общий доступ по ссылке (только чтение)
            sh.share(None, perm_type="anyone", role="reader")
        sh.share("alexandr.maximov.official@gmail.com", perm_type="user", role="writer")
        sh.share("gutarovrenat076@gmail.com", perm_type="user", role="writer")
        sh.share(
            "gutarovrenat@my-project-prices-438418.iam.gserviceaccount.com",
            perm_type="user",
            role="writer",
        )
        sh.share(
            "acc-459@mypython-304810.iam.gserviceaccount.com",
            perm_type="user",
            role="writer",
        )
        sh.share("wbdanilagpt@gmail.com", perm_type="user", role="writer")
        sh.share(
            "service-account-email@project.iam.gserviceaccount.com",
            perm_type="user",
            role="writer",
        )
        return sh, spreadsheet_id, spreadsheet_url

    def _worksheet_exists(self, sh: gspread.Spreadsheet, title: str) -> bool:
        try:
            sh.worksheet(title)
            return True
        except WorksheetNotFound:
            return False

    # ---------- бизнес-операции ----------

    def append_admin_row(
        self, admin_key: str, admin_sheet_name: str, row_dict: Dict[str, Any]
    ) -> None:
        """
        Добавить строку на админ-лист по заголовкам первой строки.
        Все через gspread.
        """
        sh = self.open_by_key(admin_key)
        ws = sh.worksheet(admin_sheet_name)
        header = ws.row_values(1)
        row: List[Any] = [row_dict.get(col, "") for col in header]
        ws.append_row(row, value_input_option="USER_ENTERED")

    def bootstrap_worksheets(self, sh: gspread.Spreadsheet) -> None:
        """
        Переименовать стандартный лист в 'Отзывы', добавить заголовки,
        при отсутствии — создать лист 'Вопросы' с теми же заголовками,
        и упорядочить листы.
        """
        default_ws = sh.sheet1
        default_ws.update_title(SHEET_FEEDBACKS)
        default_ws.insert_row(HEADERS, 1)

        if not self._worksheet_exists(sh, SHEET_QUESTIONS):
            ws_questions = sh.add_worksheet(title=SHEET_QUESTIONS, rows=1000, cols=26)
            ws_questions.insert_row(HEADERS, 1)

        # reorder ожидает объекты Worksheet или их id; передаем сами объекты
        sh.reorder_worksheets(
            [sh.worksheet(SHEET_FEEDBACKS), sh.worksheet(SHEET_QUESTIONS)]
        )

    # ---------- удобные утилиты ----------

    def ensure_headers(self, ws: gspread.Worksheet, headers: List[str]) -> None:
        """
        Гарантировать, что первая строка равна headers (перезаписывает 1-ю строку).
        """
        current = ws.row_values(1)
        if current != headers:
            # очищаем и ставим новые заголовки
            ws.delete_rows(1)
            ws.insert_row(headers, 1)

    def upsert_row_by_key(
        self,
        ws: gspread.Worksheet,
        key_column_name: str,
        key_value: Any,
        row_dict: Dict[str, Any],
    ) -> None:
        """
        Обновить строку по значению ключевого столбца (или вставить, если не найдено).
        Сопоставляет по заголовкам 1-й строки.
        """
        header = ws.row_values(1)
        try:
            key_col_idx = header.index(key_column_name) + 1  # 1-based
        except ValueError:
            raise ValueError(f"Столбец '{key_column_name}' не найден в заголовке")

        # ищем существующую строку
        cell = ws.find(str(key_value), in_column=key_col_idx)
        row_values = [row_dict.get(col, "") for col in header]

        if cell:
            # обновляем всю строку
            ws.update(
                f"A{cell.row}:{gspread.utils.rowcol_to_a1(cell.row, len(header))}",
                [row_values],
            )
        else:
            # добавляем новую
            ws.append_row(row_values, value_input_option="USER_ENTERED")
