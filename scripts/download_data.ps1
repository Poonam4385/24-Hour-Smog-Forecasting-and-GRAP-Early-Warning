# Requires a valid Kaggle API authentication configuration.
python -m pip install kaggle
kaggle datasets download -d rohanrao/air-quality-data-in-india -p data/raw --unzip
