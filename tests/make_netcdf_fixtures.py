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

"""Recreate the NetCDF samples with the netCDF4 package.

    sample.nc         format 1 (classic): a record variable, a fixed one,
                      global attributes no convention names
    sample_cf.nc      format 2 (64-bit offsets): the CF and ACDD global
                      attributes, a number among them
    sample_cdf5.nc    format 5 (64-bit data)

Needs netCDF4 and numpy.  Run from the repository root:
python tests/make_netcdf_fixtures.py

The files carry the time they were made in `history`, so each run differs.
The generated files are committed and the tests need none of this.
"""
import os

import netCDF4
import numpy

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
SAMPLES = (
    ("sample.nc", "NETCDF3_CLASSIC", {}),
    ("sample_cf.nc", "NETCDF3_64BIT_OFFSET", {
        "title": "Reef survey", "institution": "Marine Lab", "source": "CTD casts",
        "comment": "Provisional", "creator_name": "Ann Lee", "revision": numpy.int32(3)}),
    ("sample_cdf5.nc", "NETCDF3_64BIT_DATA", {}),
)


def write(path, kind, attributes):
    with netCDF4.Dataset(path, "w", format=kind) as dataset:
        dataset.Conventions = "CF-1.8"
        dataset.history = "made for the metacrud tests"
        dataset.setncatts(attributes)
        dataset.createDimension("time", None)
        dataset.createDimension("depth", 3)
        depth = dataset.createVariable("depth", "f4", ("depth",))
        depth.units = "m"
        depth.long_name = "depth below datum"
        depth[:] = [0.5, 5.0, 12.5]
        temp = dataset.createVariable("temp", "f8", ("time", "depth"))
        temp.units = "degC"
        temp[:] = numpy.arange(12, dtype="f8").reshape(4, 3) + 0.25
        flag = dataset.createVariable("flag", "i2", ("time",))
        flag[:] = [1, 0, 1, 1]


def main():
    for name, kind, attributes in SAMPLES:
        write(os.path.join(FIXTURES, name), kind, attributes)


if __name__ == "__main__":
    main()
