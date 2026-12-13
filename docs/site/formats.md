# Supported formats

Each kind of file keeps its metadata in a place of its own, so that other
programs see it too. This is the list `metacrud formats` prints: the name of
each format, what it is, the file extensions it is known by, and where in
such a file the metadata is stored. Section 9 of [the guide](guide.md) says
more about each place.

```text
png      PNG image                                    .png
           stored as: XMP packet in an iTXt chunk
jpeg     JPEG image                                   .jpg .jpeg .jpe
           stored as: XMP packet in an APP1 segment (Extended XMP past 64 KB)
gif      GIF image                                    .gif
           stored as: XMP packet in an application extension
webp     WebP image                                   .webp
           stored as: XMP packet in an 'XMP ' chunk
wav      WAV sound                                    .wav .wave
           stored as: XMP packet in a '_PMX' chunk, and the file's own 'INFO' tags
avi      AVI video                                    .avi
           stored as: XMP packet in a '_PMX' chunk, and the file's own 'INFO' tags
mp3      MP3 sound                                    .mp3
           stored as: XMP packet in a 'PRIV' frame of the ID3v2 tag, and the tag's own frames
flac     FLAC sound                                   .flac
           stored as: Vorbis comments: TITLE, ARTIST, DESCRIPTION, the rest in METACRUD
ogg      Ogg sound (Vorbis, Opus)                     .ogg .oga .opus
           stored as: Vorbis comments: TITLE, ARTIST, DESCRIPTION, the rest in METACRUD
mp4      MP4 video and sound                          .mp4 .m4v .m4a
           stored as: XMP packet in a 'uuid' box at the end of the file
quicktime QuickTime movie                              .mov .qt
           stored as: XMP packet in the movie header's user data ('moov/udta/XMP_')
heif     HEIC and AVIF pictures                       .heic .heif .avif
           stored as: XMP packet as an item of the 'meta' box, its bytes in a box at the end
tiff     TIFF image                                   .tif .tiff
           stored as: XMP packet in tag 700 of the first image directory
svg      SVG image                                    .svg
           stored as: XMP packet in the <metadata> element
pdf      PDF document                                 .pdf
           stored as: XMP metadata stream, added by incremental update
ooxml    Word, PowerPoint and Excel (Office Open XML) .docx .docm .dotx .pptx .pptm .potx .ppsx .xlsx .xlsm .xltx
           stored as: docProps/core.xml and docProps/custom.xml inside the package
ole-office Word, Excel and PowerPoint, older formats    .doc .dot .xls .xlt .ppt .pps .pot
           stored as: the SummaryInformation and DocumentSummaryInformation property streams
odf      OpenDocument (LibreOffice) documents         .odt .ods .odp .odg .ott .ots .otp .otg
           stored as: meta.xml inside the package
epub     EPUB book                                    .epub
           stored as: the package file's <metadata> element
zip      ZIP archive                                  .zip
           stored as: block of lines in the archive comment
tar      tar archive                                  .tar
           stored as: a record in a pax global header at the start of the archive
hdf5     HDF5 (needs the h5py package)                .h5 .hdf5
           stored as: attributes of the root group, and of the datasets
netcdf   NetCDF (NetCDF-4 needs the h5py package)     .nc
           stored as: global attributes, and attributes of the variables
parquet  Parquet                                      .parquet
           stored as: key-value metadata of the footer
json     JSON and JSON-LD                             .json .jsonld
           stored as: a metacrud member of the top-level object, as JSON-LD or plain
notebook Jupyter notebook                             .ipynb
           stored as: the notebook's metadata object
text     Plain text                                   .txt .text .log
           stored as: comment block at the top of the file
csv      Delimited data (CSV, TSV)                    .csv .tsv .tab
           stored as: comment block above the header row
xml      XML and XHTML                                .xml .xhtml
           stored as: <?metacrud ... ?> processing instruction at the top of the file
code-hash Source and config files with # comments      .py .pyw .pyi .pyx .pxd .sh .bash .zsh .ksh .fish .rb .rake .gemspec .pl .pm .r .jl .yaml .yml .toml .ps1 .psm1 .psd1 .tcl .mk .cmake .nim .ex .exs .awk .conf .cfg .properties .tf .tfvars .nix .gd .cr .dockerfile
           stored as: '#' comment block at the top of the file
code-slash Source files with // comments                .c .h .cc .cpp .cxx .hpp .hh .hxx .cs .java .js .mjs .cjs .jsx .ts .tsx .go .rs .swift .kt .kts .scala .sc .dart .groovy .gradle .v .sv .svh .zig .proto .glsl .vert .frag .hlsl .cu .cuh .mm .fs .fsx .fsi .pas .d .scss .less .sass .jsonc .json5 .qml .sol .vala .hx
           stored as: '//' comment block at the top of the file
code-php PHP                                          .php
           stored as: '//' comment block at the top of the file
code-dash Source files with -- comments                .sql .lua .hs .adb .ads .vhd .vhdl .elm .applescript
           stored as: '--' comment block at the top of the file
code-semi Lisp-family source                           .lisp .lsp .cl .el .scm .ss .rkt .clj .cljs .cljc .edn
           stored as: ';;' comment block at the top of the file
code-ini INI files                                    .ini
           stored as: ';' comment block at the top of the file
code-percent TeX and Erlang                               .tex .sty .erl .hrl
           stored as: '%' comment block at the top of the file
code-quote Visual Basic                                 .vb .vbs .bas
           stored as: ''' comment block at the top of the file
code-rem Windows batch files                          .bat .cmd
           stored as: '@REM' comment block at the top of the file
code-bang Fortran (free form)                          .f90 .f95 .f03 .f08
           stored as: '!' comment block at the top of the file
asciidoc AsciiDoc                                     .adoc .asciidoc
           stored as: '//' comment block at the top of the file
org      Org                                          .org
           stored as: '#' comment block at the top of the file
markdown Markdown                                     .md .markdown
           stored as: <!-- ... --> comment block at the top of the file
html     HTML and HTML-based components               .html .htm .vue .svelte
           stored as: <!-- ... --> comment block at the top of the file
css      CSS                                          .css
           stored as: /* ... */ comment block at the top of the file
code-ml  OCaml and Standard ML                        .ml .mli .sml
           stored as: (* ... *) comment block at the top of the file
mdx      MDX                                          .mdx
           stored as: {/* ... */} comment block at the top of the file
rst      reStructuredText                             .rst .rest
           stored as: '..' comment block at the top of the file
```

A file is recognized by what it holds first (a PNG named `notes.txt` is a
PNG) and then by its extension or name. A script with no extension that
begins with `#!` is handled as text with `#` comments. Anything else is
refused as an unsupported format, and so is a file that does not hold what
its extension says.
