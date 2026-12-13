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

"""Recreate the HDF5 samples.

    sample.h5         written by h5py: a dataset, a group with a dataset,
                      attributes of someone else's (one of them a number)
    sample_nc4.nc     a NetCDF-4 file written by the netCDF4 package, with
                      the title and institution its conventions name and a
                      compressed variable

Needs h5py, netCDF4 and numpy.  Run from the repository root:
python tests/make_hdf5_fixtures.py

The generated files are committed.  The tests on them are skipped where
h5py is not installed.
"""
import os

import h5py
import netCDF4
import numpy

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def write_hdf5(path):
    with h5py.File(path, "w") as file:
        depth = file.create_dataset("depth", data=[0.5, 5.0, 12.5])
        depth.attrs["units"] = "m"
        casts = file.create_group("casts")
        casts.attrs["station"] = "R-12"
        casts.create_dataset("temp", data=numpy.arange(6, dtype="f8").reshape(2, 3) + 0.25)
        file.attrs["owner"] = "Marine Lab"
        file.attrs["revision"] = 3


def write_netcdf4(path):
    with netCDF4.Dataset(path, "w", format="NETCDF4") as dataset:
        dataset.title = "Reef survey"
        dataset.institution = "Marine Lab"
        dataset.history = "made for the metacrud tests"
        dataset.createDimension("time", None)
        dataset.createDimension("depth", 3)
        depth = dataset.createVariable("depth", "f4", ("depth",))
        depth.units = "m"
        depth[:] = [0.5, 5.0, 12.5]
        temp = dataset.createVariable("temp", "f8", ("time", "depth"), zlib=True)
        temp.units = "degC"
        temp[:] = numpy.arange(12, dtype="f8").reshape(4, 3) + 0.25


def main():
    write_hdf5(os.path.join(FIXTURES, "sample.h5"))
    write_netcdf4(os.path.join(FIXTURES, "sample_nc4.nc"))


if __name__ == "__main__":
    main()
