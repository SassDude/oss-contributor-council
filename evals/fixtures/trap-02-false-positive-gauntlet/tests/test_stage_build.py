from src.stage_build import stage_build


def test_installer_can_reuse_boot_menu(tmp_path):
    stage = tmp_path / "stage"
    stage_build(stage, lambda root: tuple(root.iterdir()))
    assert (stage / "grub.cfg").exists()
