"""Tests for parser quality — Phase 1.

Run: python3 -m pytest test_parser_quality.py -v
"""
import pytest
from parser_module import _build_full_name, _validate_item, _detect_sim_type
from dictionaries import get_iphone_sim_type, get_samsung_sim_type


# === Test _build_full_name ===

class TestBuildFullName:
    def test_brand_always_first(self):
        assert _build_full_name("Apple", "iPhone", "17 Pro Max", "256GB", "Black") \
            .startswith("Apple")

    def test_iphone_with_sim(self):
        name = _build_full_name("Apple", "iPhone", "17 Pro Max", "256GB", "Black", "eSIM")
        assert name == "Apple iPhone 17 Pro Max 256GB Black eSIM"

    def test_iphone_dual_sim(self):
        name = _build_full_name("Apple", "iPhone", "16 Pro Max", "512GB", "Gold", "SIM + eSIM")
        assert name == "Apple iPhone 16 Pro Max 512GB Gold SIM + eSIM"

    def test_honor_no_duplicate(self):
        """brand=Honor, product=Honor → product removed"""
        name = _build_full_name("Honor", "Honor", "400 Pro", "512GB", "Black")
        assert name == "Honor 400 Pro 512GB Black"

    def test_dyson_strip_brand_from_product(self):
        """brand=Dyson, product=Dyson Hair Dryer → 'Dyson' removed from product"""
        name = _build_full_name("Dyson", "Dyson Hair Dryer", "HD17 Supersonic R", "", "Nickel/Copper")
        assert name == "Dyson Hair Dryer HD17 Supersonic R Nickel/Copper"

    def test_macbook_full(self):
        name = _build_full_name("Apple", "MacBook", "Pro 16 M5 Max", "", "Space Black")
        assert name == "Apple MacBook Pro 16 M5 Max Space Black"

    def test_samsung_full(self):
        name = _build_full_name("Samsung", "Galaxy S", "S25 Ultra", "256GB", "Titanium Black")
        assert name == "Samsung Galaxy S S25 Ultra 256GB Titanium Black"

    def test_color_translation(self):
        """Russian color should be translated"""
        name = _build_full_name("Apple", "iPhone", "17", "256GB", "черный")
        assert "Black" in name
        assert "черный" not in name

    def test_empty_optional_fields(self):
        name = _build_full_name("DJI", "Mavic", "4 Pro", "", "")
        assert name == "DJI Mavic 4 Pro"


# === Test _validate_item ===

class TestValidateItem:
    # Valid items
    def test_valid_phone(self):
        assert _validate_item("Apple", "iPhone", "17 Pro Max", "256GB", "Телефоны") is True

    def test_valid_macbook(self):
        assert _validate_item("Apple", "MacBook", "Pro 16 M5", "", "Компьютеры") is True

    def test_valid_dyson_vacuum(self):
        assert _validate_item("Dyson", "Dyson", "V16 Piston Animal", "", "Пылесосы") is True

    def test_valid_dyson_dryer(self):
        assert _validate_item("Dyson", "Dyson Hair Dryer", "HD17", "", "Фены") is True

    def test_valid_watch(self):
        assert _validate_item("Apple", "Apple Watch", "Series 11", "", "Часы") is True

    def test_valid_accessory(self):
        """Accessories only need brand + product"""
        assert _validate_item("Apple", "Apple Pencil", "", "", "Аксессуары") is True

    # Invalid (garbage) items
    def test_reject_phone_no_model(self):
        assert _validate_item("Apple", "iPhone", "", "256GB", "Телефоны") is False

    def test_reject_phone_no_storage(self):
        assert _validate_item("Apple", "iPhone", "17 Pro Max", "", "Телефоны") is False

    def test_reject_brand_only(self):
        assert _validate_item("Apple", "", "", "", "") is False

    def test_reject_dyson_no_model(self):
        assert _validate_item("Dyson", "Dyson", "", "", "Пылесосы") is False

    def test_reject_watch_no_model(self):
        assert _validate_item("Apple", "Apple Watch", "", "", "Часы") is False

    def test_reject_no_brand(self):
        assert _validate_item("", "iPhone", "17", "256GB", "Телефоны") is False


# === Test iPhone SIM rules ===

class TestIPhoneSIMRules:
    # eSIM-only (US, CA, JP, AE, SA, BH, KW, QA, OM, MX, GU, PR, VI)
    @pytest.mark.parametrize("country", ["US", "CA", "JP", "AE", "SA", "BH", "KW", "QA", "OM", "MX"])
    def test_iphone17_esim_only(self, country):
        assert get_iphone_sim_type("17 Pro Max", country) == "eSIM"

    @pytest.mark.parametrize("country", ["US", "CA", "JP", "AE", "KW"])
    def test_iphone16_esim_only(self, country):
        assert get_iphone_sim_type("16 Pro Max", country) == "eSIM"

    @pytest.mark.parametrize("country", ["US", "CA", "JP", "AE", "KW"])
    def test_iphone14_esim_only(self, country):
        assert get_iphone_sim_type("14 Pro", country) == "eSIM"

    # iPhone 13 in US still has SIM slot
    def test_iphone13_us_has_sim(self):
        assert get_iphone_sim_type("13", "US") == "SIM + eSIM"

    # Continental China = 2 SIM
    def test_iphone17_china_dual(self):
        assert get_iphone_sim_type("17 Pro Max", "CN") == "2 SIM"

    def test_iphone16_china_dual(self):
        assert get_iphone_sim_type("16", "CN") == "2 SIM"

    # China exceptions
    def test_iphone_air_china_esim(self):
        """iPhone Air = eSIM everywhere, even China"""
        assert get_iphone_sim_type("17 Air", "CN") == "eSIM"

    def test_iphone16e_china_sim_esim(self):
        """16e = SIM + eSIM even in China"""
        assert get_iphone_sim_type("16E", "CN") == "SIM + eSIM"

    def test_iphone_se_china_sim_esim(self):
        """SE = SIM + eSIM everywhere"""
        assert get_iphone_sim_type("SE", "CN") == "SIM + eSIM"

    # Hong Kong
    def test_iphone17_hk_nano_esim(self):
        """iPhone 17 in HK changed to SIM + eSIM (not dual nano!)"""
        assert get_iphone_sim_type("17 Pro Max", "HK") == "SIM + eSIM"

    def test_iphone16_hk_dual_nano(self):
        """iPhone 16 in HK = 2 SIM"""
        assert get_iphone_sim_type("16 Pro Max", "HK") == "2 SIM"

    def test_iphone15_hk_dual_nano(self):
        assert get_iphone_sim_type("15 Pro", "HK") == "2 SIM"

    def test_iphone13mini_hk_exception(self):
        """13 mini in HK = SIM + eSIM (exception)"""
        assert get_iphone_sim_type("13 Mini", "HK") == "SIM + eSIM"

    # Rest of world
    @pytest.mark.parametrize("country", ["EU", "GB", "AU", "KR", "IN", "BR", "RU", "SG", "VN"])
    def test_iphone_rest_of_world(self, country):
        assert get_iphone_sim_type("17 Pro Max", country) == "SIM + eSIM"

    # No region = empty
    def test_no_region(self):
        assert get_iphone_sim_type("17 Pro Max", "") == ""


# === Test Samsung SIM rules ===

class TestSamsungSIMRules:
    def test_s25ultra_china_dual(self):
        assert get_samsung_sim_type("S25 Ultra", "CN") == "2 SIM"

    def test_s25ultra_global(self):
        assert get_samsung_sim_type("S25 Ultra", "AE") == "SIM + eSIM"

    def test_zflip7_global(self):
        assert get_samsung_sim_type("Flip 7", "US") == "SIM + eSIM"

    def test_a_series_skip(self):
        """A-series should not auto-detect SIM"""
        assert get_samsung_sim_type("A56", "AE") == ""


# === Test SIM detection integration ===

class TestDetectSIMType:
    def test_apple_iphone_detected(self):
        assert _detect_sim_type("Apple", "iPhone", "17 Pro Max", "US") == "eSIM"

    def test_samsung_galaxy_s_detected(self):
        assert _detect_sim_type("Samsung", "Galaxy S", "S25 Ultra", "CN") == "2 SIM"

    def test_samsung_galaxy_z_detected(self):
        assert _detect_sim_type("Samsung", "Galaxy Z", "Fold 7", "US") == "SIM + eSIM"

    def test_honor_not_detected(self):
        """Non-iPhone/Samsung should return empty"""
        assert _detect_sim_type("Honor", "Honor", "400 Pro", "IN") == ""

    def test_macbook_not_detected(self):
        assert _detect_sim_type("Apple", "MacBook", "Pro 16 M5", "US") == ""

    def test_no_region_empty(self):
        assert _detect_sim_type("Apple", "iPhone", "17", "") == ""
