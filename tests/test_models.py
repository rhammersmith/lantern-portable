"""RAM-aware GGUF selection. No llama-server is started."""
import os

from portable.models import GB, STRONG_RAM_BYTES, discover, select_ai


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
    assert "32 GB" in info["note"]
    assert not os.path.exists(info["model"]) or info["model_name"] != "gemma-4-26B-A4B-it-Q4_K_M.gguf"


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
