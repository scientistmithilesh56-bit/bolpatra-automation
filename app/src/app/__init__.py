from streamlit.web import bootstrap
import streamlit.config as config
import os

# Set the working directory to the current file's directory
os.chdir(os.getcwd())


def _config():
    port = os.getenv("PLAYGROUND_PORT", 8505)
    config.set_option("server.port", port)
    config.set_option("server.address", "0.0.0.0")
    config.set_option("browser.gatherUsageStats", False)
    config.set_option("server.headless", True)
    config.set_option("theme.base", "light")

    config.set_option("theme.baseFontSize", 16)

    if os.getenv("IS_DOCKER", "False") == "True":
        config.set_option("server.fileWatcherType", None)
        # config.set_option("theme.base", "light")


def run():
    _config()
    bootstrap.run("src/app/index.py", False, "", [])
