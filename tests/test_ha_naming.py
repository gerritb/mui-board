"""Room icon / label / zone guesses of the HA integration (custom_components/mui_board/naming.py)."""
import importlib.util
import os

from muiboard import scene

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "mui_board_naming", os.path.join(HERE, "..", "custom_components", "mui_board", "naming.py"))
naming = importlib.util.module_from_spec(spec)
spec.loader.exec_module(naming)


def test_icons_from_names_and_mdi():
    cases = {"Schlafzimmer": "bed", "Gästezimmer": "bed", "Küche": "pot", "Esszimmer": "table",
             "Wohnzimmer": "sofa", "Badezimmer OG": "tub", "Büro": "desk", "Garage": "car",
             "Sauna": "steam", "Garten": "tree", "Schuppen": "shed", "Treppenhaus": "stairs",
             "Flur EG": "door", "Windfang": "door", "Keller": "box", "Hobbyraum": "heart"}
    for name, icon in cases.items():
        assert naming.guess_icon(name) == icon, name
    assert naming.guess_icon("Hobbyraum", "mdi:bed-empty") == "bed"  # the area's own icon wins
    assert naming.guess_icon("Lounge", "mdi:television") == "sofa"


def test_icons_exist_on_the_board():
    names = ["Schlafzimmer", "Küche", "Esszimmer", "Wohnzimmer", "Bad", "Büro", "Garage", "Sauna",
             "Garten", "Schuppen", "Treppe", "Flur", "Keller", "Hobbyraum"]
    assert {naming.guess_icon(n) for n in names} <= set(scene.ICONS)
    assert {i for _, i in naming._MDI_ICONS} <= set(scene.ICONS)


def test_short_labels():
    assert naming.short_label("Badezimmer OG") == "Bad"
    assert naming.short_label("Schlafzimmer") == "Schlaf"
    assert naming.short_label("Gästezimmer") == "Gast"
    assert naming.short_label("Flur EG") == "Flur"
    assert naming.short_label("Treppenhaus") == "Treppe"
    assert naming.short_label("Hobbyraum") == "Hobbyraum"
    assert naming.short_label("Spielzimmer") == "Spiel"


def test_zones_like_my_house():
    g = naming.guess_zone
    assert g("Schlafzimmer", "Obergeschoss", None) == "og"
    assert g("Küche", "Erdgeschoss", None) == "eg"
    assert g("Büro", "Zwischengeschoss", None) == "wing"
    assert g("Garage", "Erdgeschoss", None) == "wing"
    assert g("Sauna", "Erdgeschoss", None) == "garden"
    assert g("Garten", "Erdgeschoss", None) == "garden"
    assert g("Schuppen", "Erdgeschoss", None) == "garden"
    assert g("Keller", "Keller", None) is None
    assert g("Room", "Level", 1) == "og" and g("Room", "Level", 0) == "eg"
    assert g("Room", "Level", 0.5) == "wing" and g("Room", "Level", -1) is None
    assert g("Room", None, None) is None


def test_robot_rooms_find_their_areas():
    areas = [("schlafzimmer", "Schlafzimmer", "og"), ("kinderzimmer_1", "Hobbyraum", "og"),
             ("kinderzimmer_2", "Gästezimmer", "og"), ("badezimmer_og", "Badezimmer OG", "og"),
             ("badezimmer_eg", "Badezimmer EG", "eg"), ("flur", "Flur EG", "eg"),
             ("flur_og", "Flur OG", "og"), ("kuche", "Küche", "eg")]
    m = naming.match_robot_room
    assert m("Gästezimmer", areas, "og") == "kinderzimmer_2"
    assert m("Schlafzimmer", areas, "og") == "schlafzimmer"
    assert m("Hauptschlafzimmer", areas, "og") == "schlafzimmer"
    assert m("Badezimmer", areas, "og") == "badezimmer_og"
    assert m("Badezimmer", areas, "eg") == "badezimmer_eg"
    assert m("Flur", areas, "og") == "flur_og"
    assert m("Küche", areas, "og") == "kuche"
    assert m("Dachboden", areas, "og") is None and m("", areas) is None


def test_trash_kinds():
    k = naming.trash_kinds
    assert k("Biotonne, Restmülltonne") == {"bio", "rest"}
    assert k("Gelbe Tonne") == {"gelb"} and k("Blaue Tonne") == {"papier"}
    assert k("Weihnachtsbäume") == set() and k("Mobile Schadstoffsammlung") == set()


def test_lamp_labels_drop_the_room():
    lab = naming.lamp_label
    assert lab("Küche Spot Herd", "Küche") == "Spot Herd"
    assert lab("Kueche Spots", "Küche") == "Spots"
    assert lab("Thekenleuchten", "Küche") == "Thekenleuchten"
    assert lab("Küche", "Küche") == "Küche"  # nothing else left: keep it
    assert lab("Badezimmer OG Spiegel", "Badezimmer OG") == "Spiegel"
