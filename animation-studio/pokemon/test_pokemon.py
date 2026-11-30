import unittest
from fractions import Fraction

from battle import effectiveness, pilot_battle
from challenge import Challenge
from knowledge import load
from production import fictional_run


class PokemonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load()

    def player(self,rules=None):
        run=Challenge(self.data,rules or {})
        run.event({"id":"start","kind":"rules"})
        run.event({"id":"mudkip","kind":"starter","species":"mudkip","level":5,"member":"clip","nickname":"Clip"})
        run.event({"id":"items","kind":"balls"})
        return run

    def encounter(self,run,tag,area="route-101",species="poochyena",level=2,**more):
        return run.event({"id":tag,"kind":"encounter","area":area,"species":species,"level":level,**more})

    def test_type_rules_are_emerald_specific(self):
        self.assertEqual(effectiveness(self.data,"water",["rock","ground"]),Fraction(4))
        self.assertEqual(effectiveness(self.data,"water",["rock"]),Fraction(2))
        self.assertEqual(effectiveness(self.data,"dark",["steel"]),Fraction(1,2))
        self.assertEqual(self.data["moves"]["rock-tomb"]["power"],50)
        self.assertEqual(self.data["moves"]["water-gun"]["class"],"special")

    def test_flee_uses_first_eligible_encounter(self):
        c=self.player()
        self.assertEqual(self.encounter(c,"first")["eligibility"],"first eligible")
        c.event({"id":"flight","kind":"run","area":"route-101"})
        self.assertEqual(self.encounter(c,"repeat")["eligibility"],"ineligible")
        with self.assertRaises(ValueError):
            c.event({"id":"catch","kind":"caught","area":"route-101","member":"pooch","nickname":"Pooch"})

    def test_optional_rules_and_documented_changes(self):
        c=self.player({"hardcore":True,"levelCap":15})
        with self.assertRaises(ValueError):
            c.event({"id":"free-swap","kind":"switch","member":"clip","betweenOpponentsOffer":True})
        with self.assertRaises(ValueError):
            c.event({"id":"potion","kind":"bag-item","duringBattle":True,"item":"potion"})
        with self.assertRaises(ValueError):
            c.event({"id":"before-cap","kind":"level","member":"clip","level":16})
        e=c.event({"id":"cap-update","kind":"rule-change","reason":"Advance to the next cap.",
                   "changes":{"levelCap":19}})
        self.assertEqual(e["previous"]["levelCap"],15)
        c.event({"id":"at-level","kind":"level","member":"clip","level":16})
        c.event({"id":"evolve","kind":"evolve","member":"clip","species":"marshtomp"})
        c.event({"id":"faint","kind":"faint","member":"clip"})
        with self.assertRaises(ValueError):
            c.event({"id":"again","kind":"switch","member":"clip"})
        self.assertEqual(c.team["clip"]["species"],"marshtomp")
        self.assertEqual(c.team["clip"]["status"],"fainted")

    def test_shiny_exception_and_dupes_are_explicit(self):
        c=self.player({"shiny":True,"dupes":True})
        self.encounter(c,"first")
        c.event({"id":"caught","kind":"caught","area":"route-101","member":"pooch","nickname":"Pooch"})
        retry=self.encounter(c,"shiny",shiny=True)
        self.assertEqual(retry["eligibility"],"shiny exception")
        c.event({"id":"caught-shiny","kind":"caught","area":"route-101","member":"shiny","nickname":"Rare"})
        other=self.encounter(c,"dupe","petalburg-woods",level=5)
        self.assertEqual(other["eligibility"],"ineligible")

    def test_repeatable_battle_specific_consequences(self):
        initial,events,clip,receipt,nose=pilot_battle(self.data,0)
        actions={e["id"]:e for e in events}
        self.assertEqual([m["level"] for m in initial["opponents"]],[12,12,15])
        self.assertEqual(actions["geodude-a-hit"]["after"]["hp"],0)
        self.assertEqual(actions["geodude-a-hit"]["effectiveness"],4)
        self.assertEqual(actions["nosepass-rock-one"]["after"]["speedStage"],-1)
        berry=actions["nosepass-berry"]
        self.assertEqual(berry["after"]["hp"]-berry["before"]["hp"],10)
        self.assertEqual(clip["hp"],13)
        self.assertEqual(receipt["hp"],16)
        self.assertTrue(actions["absorb-3"]["critical"])
        self.assertEqual(nose["hp"],0)
        run,_=fictional_run(self.data)
        self.assertEqual(run["badges"],["stone"])


if __name__=="__main__":
    unittest.main()
