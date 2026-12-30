"""Backend adapter for the shared corrected source extractor."""
from config import settings
from shared.feature_extraction import extract_source_file, scan_project
from shared.source_paths import LANGUAGE_BY_EXTENSION, is_supported_source_path, should_exclude_path


class MetricExtractionService:
    MAX_FULL_REPOSITORY_FILES = settings.max_source_files_per_run
    LANGUAGE_BY_EXTENSION = LANGUAGE_BY_EXTENSION

    def __init__(self, include_legacy=True):
        self.include_legacy = include_legacy

    def extract_from_project(self, project_path, target_files=None):
        return scan_project(project_path, target_files, self.MAX_FULL_REPOSITORY_FILES, self.include_legacy)

    def extract_from_target_files(self, project_path, target_files):
        return self.extract_from_project(project_path, target_files)

    is_supported_source_path = staticmethod(is_supported_source_path)
    should_exclude_path = staticmethod(should_exclude_path)

    def extract_from_file(self, file_path, extension=None):
        return extract_source_file(file_path, include_legacy=self.include_legacy)

    extract_from_python_file = extract_from_file
    extract_from_java_file = extract_from_file
    extract_from_cpp_file = extract_from_file
