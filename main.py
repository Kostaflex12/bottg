import logging
from app.runtime import run
from app.bot.bot import main
from config.config import load_config


if __name__ == '__main__':
    config = load_config()
    logging.basicConfig(level=config.log_level, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    try:
        run(main(config))
    except KeyboardInterrupt:
        pass
