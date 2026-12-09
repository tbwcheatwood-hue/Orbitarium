import json, math, os, tempfile, unittest
from pathlib import Path
import physics as p
from app import ASSETS
from core.settings import Settings

class Science(unittest.TestCase):
    def test_jpl_earth(self):
        x,y,z=p.planet("earth",0)
        self.assertAlmostEqual(x,-.177171,places=5)
        self.assertAlmostEqual(y,.967214,places=5)
        self.assertAlmostEqual(z,0,places=5)
        self.assertEqual(len(p.orbit('earth',0)),97)
        with self.assertRaises(ValueError):p.days_for('2051-01-01')
        for planet in p.ELEMENTS:
            x,y,z=p.planet(planet,0);a,e,*_=p.elements(planet,0)
            self.assertTrue(a*(1-e)-1e-7<=math.hypot(x,y,z)<=a*(1+e)+1e-7)
    def test_rays(self):
        for b,wanted in ((2.4,'Captured'),(2.59,'Captured'),(2.61,'Escapes'),(2.9,'Escapes')):
            for step in (.006,.003):
                result,pts=p.ray(b,step)
                self.assertEqual(result,wanted)
                close=min(math.hypot(*xy) for xy in pts)
                if wanted=='Captured':self.assertAlmostEqual(close,1,places=6)
                else:self.assertGreater(close,1.5)
        self.assertAlmostEqual(p.clock_ratio(2),1/math.sqrt(2))
        self.assertAlmostEqual(p.schwarzschild_radius_km(10),29.5325)
    def test_catalog(self):
        raw=json.loads((ASSETS/'catalog.json').read_text(encoding='utf-8'))
        self.assertEqual(len(raw),len({r['id'] for r in raw}))
        self.assertTrue(set(p.ELEMENTS).issubset({r['id'] for r in raw}))
        for row in raw:
            self.assertTrue(row['facts'] and row['sources'])
            self.assertTrue(all(x['url'].startswith('https://') for x in row['sources']))
        images=json.loads((ASSETS/'images.json').read_text(encoding='utf-8'))
        for item in images.values():
            self.assertTrue((ASSETS/item['file']).is_file())
            self.assertTrue(item['credit'] and item['source'] and item['kind'])
        for row in json.loads((ASSETS/'studies.json').read_text(encoding='utf-8')):
            self.assertTrue(row['measured'] and row['limit'] and row['url'].startswith('https://'))
    @unittest.skipUnless(os.environ.get('DISPLAY') or os.environ.get('ORBIT_GUI_TEST'),'needs display')
    def test_native_window(self):
        import tkinter as tk
        from app import Orbitarium
        folder=tempfile.TemporaryDirectory()
        root=tk.Tk()
        app=Orbitarium(root, settings=Settings(),
                       settings_path=Path(folder.name)/'settings.json', persist=False)
        try:
            root.update()
            self.assertTrue(root.winfo_ismapped())
            self.assertGreater(len(app.scene.find_all()),250)
            for group in ['Exoplanets','Galaxies','Nebulae','Black holes']:
                app.set_group(group);root.update()
                self.assertEqual(app.item()['group'],group)
            app.impact.set(2.49);app.redraw()
            self.assertTrue(any(app.scene.itemcget(item,'text').startswith('CAPTURED') for item in app.scene.find_all() if app.scene.type(item)=='text'))
            n=len(root.winfo_children());app.open_studies();root.update();self.assertEqual(len(root.winfo_children()),n+1)
            app.set_group('Solar System');app.select('earth');app.open_photo();root.update()
            self.assertEqual(len(root.winfo_children()),n+2)
            app.open_settings();root.update()
            dialog=app.settings_dialog
            self.assertIsNotNone(dialog)
            self.assertEqual(len(dialog.notebook.tabs()),7)
            dialog.vars['bloom'].set(False)
            dialog.vars['fov_deg'].set(72.0)
            dialog.vars['ai_enabled'].set(False)
            dialog.vars['lmstudio_port'].set('4321')
            dialog.vars['lmstudio_model'].set('local/test-model')
            dialog.apply();root.update()
            self.assertFalse(app.settings.bloom)
            self.assertEqual(app.settings.fov_deg,72.0)
            self.assertFalse(app.settings.ai_enabled)
            self.assertEqual(app.settings.lmstudio_port,4321)
            self.assertEqual(app.settings.lmstudio_model,'local/test-model')
            self.assertTrue(app.ai_button.instate(['disabled']))
            dialog.close();root.update()
            self.assertIsNone(app.settings_dialog)
        finally:
            app.close()
            folder.cleanup()

if __name__=='__main__':unittest.main()
