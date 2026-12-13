import io
import unittest
from contextlib import redirect_stdout

from budget_app.display import print_summary, print_transactions
from budget_app.models import Summary, Transaction


class DisplayTests(unittest.TestCase):
    def test_streaming_and_korean_alignment(self):
        output = io.StringIO()

        def rows():
            yield Transaction("TX-000001", "2024-01-15", "expense", "식비", 15000, "점심", ("meal",))
            self.assertIn("점심", output.getvalue())  # 다음 거래를 읽기 전에 이미 출력됨
            yield Transaction("TX-000002", "2024-01-14", "income", "food", 15000, "return", ("refund",))

        with redirect_stdout(output):
            print_transactions(rows())
        header, line, first, second = output.getvalue().splitlines()
        self.assertIn("금액", header)
        self.assertEqual(len(line), 79)
        self.assertEqual(first.index("15,000") + 2, second.index("15,000"))
        self.assertEqual(first.index("meal") + 4, second.index("refund"))

    def test_long_fields_and_control_characters(self):
        row = Transaction(
            "TX-123456789", "2024-01-15", "expense", "가족 여행 경비",
            123456789012345, "기차표\n예매\t\x1b[31m", ("가족", "부산여행"),
        )
        with redirect_stdout(io.StringIO()) as output:
            print_transactions([row])
        text = output.getvalue()
        for field in (row.id, row.category, "123,456,789,012,345", r"기차표\n예매\t\x1b[31m", "가족,부산여행"):
            self.assertIn(field, text)
        self.assertNotIn("\x1b", text)

    def test_budget_and_top_categories(self):
        report = Summary(1000, 3001, {"food": 1001, "교통": 2000}, 3000)
        with redirect_stdout(io.StringIO()) as output:
            print_summary("2024-01", report, 1)
        text = output.getvalue()
        self.assertIn("-2,001원", text)
        self.assertIn("100.0%", text)
        self.assertIn("초과 경고", text)  # 반올림한 사용률과 무관하게 1원 초과
        self.assertIn("교통", text)
        self.assertNotIn("food", text)

    def test_exact_budget_and_no_data(self):
        with redirect_stdout(io.StringIO()) as output:
            print_summary("2024-01", Summary(0, 500, {"food": 500}, 500), 3)
            print_summary("2024-02", Summary(0, 0, {}, None), 3)
        self.assertNotIn("초과 경고", output.getvalue())
        self.assertIn("데이터 없음", output.getvalue())
