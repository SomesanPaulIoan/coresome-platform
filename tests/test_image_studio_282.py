"""Saved compositions must remain part of the authenticated media graph."""
from copy import deepcopy
import json
import unittest
from coresome import image_studio as studio


class AssetDocuments(unittest.TestCase):
    def setUp(self):
        self.asset = dict(assetId="a"*32,src="1"*64,width=64,height=64,name="First")
        self.layer = dict(type="image",id="b"*32,name="Second",opacity=1,x=0,y=0,w=64,h=64,
                          angle=0,src="2"*64,mask="3"*64,blend="source-over")
        self.view = dict(width=64,height=64,original="4"*64,mask="5"*64,layers=[self.layer])
        self.doc = dict(schema=1,id="f"*32,title="House",version=0,width=64,height=64,
                        assets=[self.asset,dict(self.asset,assetId="c"*32)],layers=[],
                        activeAsset="c"*32,views={"a"*32:self.view})

    def test_inactive_masks_and_inputs_are_included_in_signed_file_set(self):
        self.assertEqual(studio.validate_project(json.loads(json.dumps(self.doc))), {str(i)*64 for i in range(1,6)})
        old=dict(self.doc,assets=[{k:v for k,v in self.asset.items() if k!="assetId"}])
        del old["activeAsset"],old["views"]
        self.assertEqual(studio.validate_project(old),{"1"*64})

    def test_reject_stale_ids_and_invalid_dormant_documents(self):
        for bad in (dict(assets=[self.asset]*2),dict(activeAsset="0"*32),dict(inspectAsset="../escape"),
                    dict(views={"e"*32:self.view}),dict(views=[])):
            with self.assertRaises(ValueError):
                studio.validate_project(dict(self.doc,**bad))
        for bad in (dict(mask="/tmp/source"),dict(views={}),dict(width=8192),
                    dict(layers=[dict(self.layer,src="../outside")]),dict(layers=[self.layer]*49)):
            with self.assertRaises(ValueError):
                studio.validate_project(dict(self.doc,views={"a"*32:dict(self.view,**bad)}))

    def test_total_budget_is_shared(self):
        oversized=deepcopy(self.doc)
        oversized["views"]["a"*32]["layers"][0]["extra"]="x"*studio.MAX_PROJECT
        with self.assertRaises(ValueError):
            studio.validate_project(oversized)
