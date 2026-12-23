import os
import tempfile

# Must run before the app is imported: throwaway database, no downloads, no API calls.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["USE_LOCAL_MODELS"] = "0"
os.environ["GEMINI_API_KEY"] = ""
