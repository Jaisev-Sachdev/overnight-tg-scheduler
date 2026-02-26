from setuptools import setup, find_packages

setup(
    name="tg-scheduler",
    version="1.0.0",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "arrow>=1.2",
        "click>=8.0",
        "requests>=2.28",
    ],
    entry_points={
        "console_scripts": [
            "tg-schedule=tg_scheduler.cli:cli",
        ],
    },
)
