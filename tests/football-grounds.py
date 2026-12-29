"""Offline ground-to-club evidence, rejection and archive checks."""
import gzip
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(ROOT/'scripts/football-grounds.py'))
url = 'https://en.wikipedia.org/wiki/Example_Stadium'
infobox = b'''<table class="infobox vcard">
<tr><td colspan="2" class="infobox-image"><img src="//thumb.wikimedia.org/wikipedia/commons/thumb/3/32/Stadium_view.jpg/240px-Stadium_view.jpg" width="240"></td></tr>
<tr><th>Surface</th><td><a>Hybrid</a> grass<sup>[22]</sup></td></tr></table>
<table><tr><th>Surface</th><td>Different team</td></tr></table>'''


class Example:
    remaining=2
    def get(self,uri):
        if uri == url:
            return infobox
        return json.dumps({'results':{'bindings':[
          {'s':{'value':'https://www.wikidata.org/entity/Q10'},'photo':{'value':'http://commons.wikimedia.org/wiki/Special:FilePath/Real.jpg'}},
          {'s':{'value':'https://www.wikidata.org/entity/Q20'},'photo':{'value':'http://commons.wikimedia.org/wiki/Special:FilePath/First.jpg'}},
          {'s':{'value':'https://www.wikidata.org/entity/Q20'},'photo':{'value':'http://commons.wikimedia.org/wiki/Special:FilePath/Other.jpg'}},
          {'s':{'value':'https://www.wikidata.org/entity/Q12'},'photo':{'value':'http://commons.wikimedia.org/wiki/Special:FilePath/Unrelated.jpg'}}]}}).encode()


class Tests(unittest.TestCase):
    def test_infobox(self):
        info = module['parse'](infobox)
        self.assertEqual(info,{'surface':'Hybrid grass','photo':'https://commons.wikimedia.org/wiki/File:Stadium_view.jpg'})
        self.assertNotIn('surface',module['parse'](infobox.replace(b'Hybrid',b'Grass in 1980')))
        self.assertNotIn('photo',module['parse'](infobox.replace(b'/commons/',b'/en/')))
        self.assertNotIn('photo',module['parse'](infobox.replace(b'Stadium_view',b'Team_logo')))
        self.assertNotIn('photo',module['parse'](infobox.replace(b'/thumb/',b'/bad/')))
        self.assertFalse(module['parse'](infobox.replace(b'infobox',b'gallery')))
        self.assertIsNone(module['file_page']('..%2Fbad.jpg'))

    def test_exact_reference(self):
        self.assertEqual(module['wikidata'](['Q10','Q20'],Example()),
                         {'Q10':'https://commons.wikimedia.org/wiki/File:Real.jpg'})
        clubs={'1':{'stadium':dict(source=url,name='Test')},'2':{'stadium':dict(source='https://untrusted.test/',name='Test')}}
        self.assertEqual(list(module['build'](clubs,None,Example(),{})),['1'])
        previous={'1':dict(name='Old',source=url,surface='Grass')}
        self.assertFalse(module['build'](clubs,None,module['Client'](0),previous))
        previous['1']['name']='Test'
        self.assertEqual(module['build'](clubs,None,module['Client'](0),previous),previous)

    def test_published(self):
        data = module['DATA']
        grounds=json.loads(gzip.decompress((data/'grounds.json.gz').read_bytes()))
        clubs=json.loads(gzip.decompress((data/'clubs.json.gz').read_bytes()))
        self.assertGreater(len(grounds),300)
        for tid,row in grounds.items():
            st=clubs[tid]['stadium']
            self.assertEqual((row['name'],row['source']),(st['name'],st['source']))
            self.assertTrue(module['WIKI'].fullmatch(st['source']) or module['ITEM'].fullmatch(st['source']))
            self.assertTrue(row.get('photo') or row.get('surface'))
            if 'photo' in row:
                self.assertTrue(row['photo'].startswith('https://commons.wikimedia.org/wiki/File:'))
                self.assertEqual(row['photo'],module['file_page'](row['photo'].split('/wiki/File:')[1]))
            if 'surface' in row:
                self.assertNotRegex(row['surface'],r'[<>]')


if __name__=='__main__':
    unittest.main()
