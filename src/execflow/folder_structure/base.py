from filespec import Directory, File, MediaType
from filespec.files import MediaFile
from dataclasses import dataclass
from typing import Annotated

# subclasses need @dataclass too: without it filespec doesn't see the files they add
@dataclass
class DirectoryStructure(Directory):

    most_recent_log:Annotated[MediaFile, MediaType.APPLICATION_X_NDJSON] = "recent_log.jsonl"