"""Prepare a boot image and leave the staging tree for the installer."""


def stage_build(stage, make_image):
    stage.mkdir()
    (stage / "grub.cfg").write_text("set timeout=3\n", encoding="utf-8")
    return make_image(stage)
