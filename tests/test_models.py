"""RAM-aware GGUF selection. No llama-server is started."""
import os

from portable.models import GB, LIGHT_RAM_BYTES, STRONG_RAM_BYTES, discover, select_ai


def touch(directory, name):
    path = directory / name
    path.write_bytes(b"gguf")
    return path


def test_e4b_on_16gb_even_when_26b_is_present(tmp_path):
    touch(tmp_path, "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf")
    touch(tmp_path, "gemma-4-E4B-it-qat-mmproj-F16.gguf")
    touch(tmp_path, "mtp-gemma-4-E4B-it.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "mmproj-gemma-4-26B-A4B-it-f16.gguf")
    info = select_ai({"model_tier": "auto"}, str(tmp_path), 16 * GB)
    assert info["tier"] == "e4b"
    assert info["model_name"].startswith("gemma-4-E4B-it")
    assert "mmproj" in os.path.basename(info["mmproj"]).lower()
    assert info["draft"].endswith("mtp-gemma-4-E4B-it.gguf")
    assert "32 GB" in info["note"]
    assert info["strong_available"] is False


def test_26b_when_ram_and_mmproj_allow_it(tmp_path):
    touch(tmp_path, "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q8_0.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-mmproj-F16.gguf")
    info = select_ai({"model_tier": "auto", "model": "models/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"}, str(tmp_path), STRONG_RAM_BYTES)
    assert info["tier"] == "26b"
    assert info["model_name"] == "gemma-4-26B-A4B-it-Q4_K_M.gguf"
    assert info["mmproj"].endswith("gemma-4-26B-A4B-it-mmproj-F16.gguf")
    assert info["draft"] == ""
    assert info["strong_available"] is True
    # one byte under the cutoff stays on E4B
    small = select_ai({"model_tier": "auto"}, str(tmp_path), STRONG_RAM_BYTES - 1)
    assert small["tier"] == "e4b"


def test_26b_without_mmproj_stays_on_e4b(tmp_path):
    touch(tmp_path, "gemma-4-E4B-it-Q4.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    info = select_ai({"model_tier": "auto"}, str(tmp_path), 64 * GB)
    assert info["tier"] == "e4b"
    assert "mmproj" in info["note"]


def test_forced_e4b_ignores_a_large_pc(tmp_path):
    touch(tmp_path, "gemma-4-E4B-it-Q4.gguf")
    touch(tmp_path, "gemma-4-E4B-it-mmproj.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "mmproj-gemma-4-26B-A4B-it-f16.gguf")
    info = select_ai({"model_tier": "e4b"}, str(tmp_path), 64 * GB)
    assert info["tier"] == "e4b"
    assert info["strong_available"] is True


def test_forced_26b_on_a_small_pc_falls_back(tmp_path):
    touch(tmp_path, "gemma-4-E4B-it-Q4.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "mmproj-gemma-4-26B-A4B-it-f16.gguf")
    info = select_ai({"model_tier": "26b"}, str(tmp_path), 8 * GB)
    assert info["tier"] == "e4b"
    assert "32 GB" in info["note"]


def test_26b_only_and_small_ram_does_not_load_it(tmp_path):
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "mmproj-gemma-4-26B-A4B-it-f16.gguf")
    info = select_ai({"model_tier": "auto"}, str(tmp_path), 16 * GB)
    assert info["tier"] == ""
    assert "did not start" in info["note"]
    assert "26B" not in info["model_name"]
    assert not os.path.exists(info["model"])


def test_saved_26b_choice_falls_back_on_a_small_pc(tmp_path):
    """A 26B selection made on a big PC must not launch that file after the drive moves."""
    e4b = "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"
    big = "gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf"
    touch(tmp_path, e4b)
    touch(tmp_path, "gemma-4-E4B-it-qat-mmproj-F16.gguf")
    touch(tmp_path, big)
    touch(tmp_path, "gemma-4-26B-A4B-it-mmproj-F16.gguf")
    settings = {"model_tier": "26b", "model": "models/" + big, "mmproj": "models/gemma-4-26B-A4B-it-mmproj-F16.gguf"}
    low = select_ai(settings, str(tmp_path), STRONG_RAM_BYTES - 1)
    assert low["tier"] == "e4b"
    assert low["model_name"] == e4b
    assert "26B" not in os.path.basename(low["model"])
    assert "26b" not in os.path.basename(low["mmproj"]).lower()
    assert "under 32 GB" in low["note"]
    high = select_ai(settings, str(tmp_path), STRONG_RAM_BYTES)
    assert high["tier"] == "26b"
    assert high["model_name"] == big


def test_settings_path_to_26b_alone_is_not_started_under_30gib(tmp_path):
    big = "gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf"
    touch(tmp_path, big)
    touch(tmp_path, "gemma-4-26B-A4B-it-mmproj-F16.gguf")
    settings = {"model_tier": "26b", "model": "models/" + big, "mmproj": "models/gemma-4-26B-A4B-it-mmproj-F16.gguf"}
    info = select_ai(settings, str(tmp_path), 8 * GB)
    assert info["tier"] == ""
    assert not os.path.exists(info["model"])
    assert "26B" not in info["model_name"]
    assert info["mmproj"] == ""


def test_custom_settings_model_is_kept(tmp_path):
    """The Windows smoke test points settings at a tiny GGUF that is not a Gemma tier."""
    touch(tmp_path, "stories260K.gguf")
    touch(tmp_path, "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf")
    info = select_ai({"model": "models/stories260K.gguf", "model_tier": "auto", "mmproj": "", "draft": ""}, str(tmp_path), 64 * GB)
    assert info["tier"] == "custom"
    assert info["model_name"] == "stories260K.gguf"
    assert info["mmproj"] == ""
    assert info["draft"] == ""


def test_embedding_file_is_optional(tmp_path):
    assert discover(str(tmp_path))["embed"] == ""
    touch(tmp_path, "Qwen3-Embedding-4B.gguf")
    assert discover(str(tmp_path))["embed"] == ""
    touch(tmp_path, "Qwen3-Embedding-0.6B-Q8_0.gguf")
    found = discover(str(tmp_path))
    assert found["embed"] == "Qwen3-Embedding-0.6B-Q8_0.gguf"
    info = select_ai({}, str(tmp_path), 8 * GB)
    assert info["embed"].endswith("Qwen3-Embedding-0.6B-Q8_0.gguf")
    assert info["tier"] == ""


def test_missing_directory_does_not_raise(tmp_path):
    info = select_ai({"model_tier": "auto"}, str(tmp_path / "nope"), 0)
    assert info["tier"] == ""
    assert info["embed"] == ""


def test_default_model_name_matches_settings():
    from portable import paths
    assert paths.DEFAULTS["model"].endswith("gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf")
    assert paths.DEFAULTS["model_tier"] == "auto"
    assert paths.DEFAULTS["setup_skipped"] is False


def test_under_6_5_gib_uses_the_lightweight_model_when_it_is_installed(tmp_path):
    touch(tmp_path, "gemma-3-1b-it-Q8_0.gguf")
    touch(tmp_path, "gemma-3-1b-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "mmproj-gemma-4-26B-A4B-it-f16.gguf")
    info = select_ai({"model_tier": "auto"}, str(tmp_path), 4 * GB)
    assert info["tier"] == "light"
    assert info["model_name"] == "gemma-3-1b-it-Q4_K_M.gguf"
    assert info["mmproj"] == ""
    assert info["draft"] == ""
    assert "6.5" in info["note"]
    assert "crawl" in info["note"]
    # one byte under the cutoff stays on the lightweight model; the cutoff itself is E4B
    edge = select_ai({"model_tier": "auto"}, str(tmp_path), LIGHT_RAM_BYTES - 1)
    assert edge["tier"] == "light"
    at = select_ai({"model_tier": "auto"}, str(tmp_path), LIGHT_RAM_BYTES)
    assert at["tier"] == "e4b"


def test_6_5_to_30_gib_defaults_to_e4b_even_if_the_lightweight_model_is_present(tmp_path):
    touch(tmp_path, "gemma-3-1b-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-E4B-it-Q4.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "mmproj-gemma-4-26B-A4B-it-f16.gguf")
    for ram in (LIGHT_RAM_BYTES, 8 * GB, 16 * GB, STRONG_RAM_BYTES - 1):
        info = select_ai({"model_tier": "auto"}, str(tmp_path), ram)
        assert info["tier"] == "e4b", ram
        assert info["model_name"].startswith("gemma-4-E4B")


def test_30_gib_and_up_still_prefers_26b_over_both_smaller_models(tmp_path):
    touch(tmp_path, "gemma-3-1b-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-E4B-it-Q4.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-mmproj-F16.gguf")
    info = select_ai({"model_tier": "auto"}, str(tmp_path), STRONG_RAM_BYTES)
    assert info["tier"] == "26b"
    assert info["model_name"] == "gemma-4-26B-A4B-it-Q4_K_M.gguf"
    assert info["strong_available"] is True


def test_4gb_with_only_a_larger_model_does_not_start_it(tmp_path):
    e4b = "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"
    touch(tmp_path, e4b)
    touch(tmp_path, "gemma-4-E4B-it-qat-mmproj-F16.gguf")
    info = select_ai({"model_tier": "auto"}, str(tmp_path), 4 * GB)
    assert info["tier"] == ""
    assert not os.path.exists(info["model"])
    assert e4b not in info["model_name"]
    assert "did not start" in info["note"]
    assert "6.5" in info["note"]
    forced = select_ai({"model_tier": "e4b", "model": "models/" + e4b}, str(tmp_path), LIGHT_RAM_BYTES - 1)
    assert forced["tier"] == ""
    assert not os.path.exists(forced["model"])
    assert "26B" not in forced["model_name"]


def test_explicit_e4b_or_26b_on_a_4gb_pc_falls_back_to_the_lightweight_model(tmp_path):
    touch(tmp_path, "gemma-3-1b-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-E4B-it-Q4.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "mmproj-gemma-4-26B-A4B-it-f16.gguf")
    for pref in ("e4b", "26b", "auto"):
        info = select_ai({"model_tier": pref}, str(tmp_path), 4 * GB)
        assert info["tier"] == "light", pref
        assert info["model_name"] == "gemma-3-1b-it-Q4_K_M.gguf"
        assert "E4B" not in os.path.basename(info["model"])


def test_explicit_lightweight_choice_is_honored_on_a_large_pc(tmp_path):
    touch(tmp_path, "gemma-3-1b-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-E4B-it-Q4.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-Q4_K_M.gguf")
    touch(tmp_path, "gemma-4-26B-A4B-it-mmproj-F16.gguf")
    info = select_ai({"model_tier": "light"}, str(tmp_path), 64 * GB)
    assert info["tier"] == "light"
    assert info["model_name"] == "gemma-3-1b-it-Q4_K_M.gguf"
    assert info["strong_available"] is True


def test_custom_small_model_still_loads_on_a_4gb_pc(tmp_path):
    touch(tmp_path, "stories260K.gguf")
    touch(tmp_path, "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf")
    info = select_ai({"model": "models/stories260K.gguf", "model_tier": "auto"}, str(tmp_path), 4 * GB)
    assert info["tier"] == "custom"
    assert info["model_name"] == "stories260K.gguf"


def test_lightweight_model_is_used_when_it_is_the_only_file_on_a_larger_pc(tmp_path):
    touch(tmp_path, "gemma-3-1b-it-Q4_K_M.gguf")
    info = select_ai({"model_tier": "auto"}, str(tmp_path), 16 * GB)
    assert info["tier"] == "light"
    assert "Gemma 3 1B" in info["label"]


def test_a_projector_file_is_not_the_lightweight_model(tmp_path):
    touch(tmp_path, "gemma-3-1b-it-mmproj-f16.gguf")
    assert discover(str(tmp_path))["light"] == ""
    touch(tmp_path, "gemma-3-1b-it-Q4_K_M.gguf")
    found = discover(str(tmp_path))
    assert found["light"] == "gemma-3-1b-it-Q4_K_M.gguf"
