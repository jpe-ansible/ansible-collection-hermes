import yaml

from _collection_files import role_dir


def test_config_step_has_its_own_tag():
    tasks = yaml.safe_load((role_dir("hermes_agent") / "tasks/main.yml").read_text())
    step = next(t for t in tasks if t.get("ansible.builtin.import_tasks") == "config_and_content.yml")
    assert {"hermes_profiles_env", "hermes_config"} <= set(step["tags"])
