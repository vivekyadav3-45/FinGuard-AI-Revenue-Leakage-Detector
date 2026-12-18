import unittest
from datetime import date
from unittest.mock import patch
from integrations import shopify_orders,shiprocket_tracking
from disputes import draft
from reconciliation import clean_data,reconcile
from test_backend import sample_data
class V3(unittest.TestCase):
    def test_shopify(self):
        order={"name":"#101","test":False,"cancelledAt":None,"paymentGatewayNames":["Cash on Delivery (COD)"],"currentTotalPriceSet":{"shopMoney":{"amount":"1500.25","currencyCode":"INR"}},"fulfillments":[{"displayStatus":"DELIVERED","deliveredAt":"2026-12-02T15:00:00Z","trackingInfo":[{"number":"12345"}]}]}
        calls=[]
        def fetch(url,headers,body):
            self.assertIn("myshopify.com/admin/api/2026-10/graphql.json",url);self.assertEqual(headers["X-Shopify-Access-Token"],"test-token")
            calls.append(body)
            if len(calls)==1:return {"data":{"orders":{"nodes":[order],"pageInfo":{"hasNextPage":True,"endCursor":"x"}}}}
            return {"data":{"orders":{"nodes":[{**order,"name":"#102","paymentGatewayNames":["unknown"]}],"pageInfo":{"hasNextPage":False,"endCursor":None}}}}
        result=shopify_orders("store.myshopify.com","test-token","2026-11-01","2026-12-18","cash on delivery (cod)",fetch)
        self.assertEqual(result["data"]["orders"][0]["amount_cents"],150025)
        self.assertEqual(len(result["data"]["orders"]),1)
        self.assertEqual(result["data"]["shipments"][0]["delivered_date"],"2026-12-02")
        self.assertTrue(result["warnings"])
        self.assertEqual(calls[1]["variables"]["cursor"],"x")
        with self.assertRaises(ValueError):shopify_orders("evil.example","x","2026-11-01","2026-12-18","COD",fetch)
    def test_shiprocket(self):
        row={"order_id":"#101","awb":"12345","shipment_status":"pending","delivered_date":""}
        def fetch(url,headers):
            self.assertTrue(url.endswith("/12345"));self.assertEqual(headers["Authorization"],"Bearer sr-test")
            return {"tracking_data":{"track_status":1,"shipment_status":7,"shipment_track":[{"awb_code":"12345","delivered_date":"2026-12-02 15:30:00"}]}}
        result=shiprocket_tracking([row],"sr-test",fetch)
        self.assertEqual(result["shipments"][0]["shipment_status"],"delivered")
        self.assertEqual(result["shipments"][0]["delivered_date"],"2026-12-02")
        with self.assertRaises(ValueError):shiprocket_tracking([row],"sr-test",lambda *args:{"tracking_data":{"track_status":0}})
    def test_dispute(self):
        data=clean_data(sample_data())
        a={"summary":reconcile(data,"2026-12-18",7),"asOf":"2026-12-18","grace":7}
        r=draft(a,"Demo company","Courier")
        self.assertEqual(r["total"],1700100);self.assertEqual(r["count"],a["summary"]["riskCount"])
        self.assertIn("DRAFT",r["draft"])
        with self.assertRaises(ValueError):draft(a,"Demo","Courier",["not-an-order"])
if __name__=="__main__":unittest.main()
