# Copyright 2026 John A. McCloud
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Recreate the Parquet samples with pyarrow.

    sample.parquet        two row groups, with the copy of its schema that
                          Arrow keeps among the footer's key-value pairs
    sample_bare.parquet   no key-value pairs at all
    sample_meta.parquet   pairs of someone else's: `owner`, and the `pandas`
                          pair as pandas writes one

Needs pyarrow.  Run from the repository root:
python tests/make_parquet_fixtures.py

The generated files are committed and the tests need none of this.
"""
import os

import pyarrow
import pyarrow.parquet

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
TABLE = pyarrow.table({
    "site": ["reef", "reef", "shore", "shore"],
    "depth": [0.5, 5.0, 12.5, 20.0],
    "count": pyarrow.array([3, None, 7, 1], pyarrow.int32()),
})
THEIRS = {"owner": "Marine Lab", "pandas": '{"index_columns": [], "columns": []}'}


def main():
    pyarrow.parquet.write_table(TABLE, os.path.join(FIXTURES, "sample.parquet"),
                                row_group_size=2)
    pyarrow.parquet.write_table(TABLE, os.path.join(FIXTURES, "sample_bare.parquet"),
                                store_schema=False, compression="none")
    pyarrow.parquet.write_table(TABLE.replace_schema_metadata(THEIRS),
                                os.path.join(FIXTURES, "sample_meta.parquet"))


if __name__ == "__main__":
    main()
