import unittest

from app.tools import ToolBox


class ToolBoxTest(unittest.TestCase):
    def setUp(self):
        self.tools = ToolBox()

    def test_safety_blocks_write_sql(self):
        result = self.tools.validate_sql_safety("delete from dwd_trade_flow")
        self.assertFalse(result.ok)

    def test_execute_select(self):
        result = self.tools.execute_sql("select cust_id, sum(amount) as total_amount from dwd_trade_flow group by cust_id")
        self.assertTrue(result.ok)
        self.assertGreater(result.data["row_count"], 0)

    def test_metadata(self):
        result = self.tools.get_metadata(table="dwd_trade_flow")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["table"], "dwd_trade_flow")


if __name__ == "__main__":
    unittest.main()
