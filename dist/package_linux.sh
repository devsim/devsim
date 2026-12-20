#!/bin/bash
set -e
set -u
set -x
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
  echo "usage: package_linux.sh directory [abi3|abi3t]"
  exit 2;
fi
ABI=${2:-abi3}
case "${ABI}" in
  abi3|abi3t) ;;
  *) echo "unsupported wheel ABI: ${ABI}" >&2; exit 2 ;;
esac

ARCH=`uname -m`
PLATFORM=linux
DEVSIM_SRC_DIR=../build/devsim/src/main

DIST_DIR=$1
DIST_BIN=${DIST_DIR}/bin
DIST_LIB=${DIST_DIR}/lib
DIST_PYDLL=${DIST_LIB}/devsim
DIST_VER=${DIST_DIR}

DLL_EXT=so
PYDLL_EXT=${ABI}.so
# DO NOT HAVE TRAILING SLASHES!
SYMDIFF_DOCUMENTATION_DIR=../external/symdiff/doc
UMFPACK_LIBRARY_FILE=../build/umfpack_lgpl/libumfpack_lgpl.${DLL_EXT}

# make the bin directory and copy binary in
mkdir "${DIST_DIR}"
mkdir -p ${DIST_BIN}
mkdir -p ${DIST_LIB}

cp -R ../lib/devsim ${DIST_LIB}
rm -f ${DIST_PYDLL}/devsim_py3*.so ${DIST_PYDLL}/devsim_py3*.pyd
cp -v ${DEVSIM_SRC_DIR}/devsim_py3.${PYDLL_EXT} ${DIST_PYDLL}
strip --strip-unneeded ${DIST_PYDLL}/*.so

mkdir -p ${DIST_DIR}/doc
cp ../doc/devsim.pdf ${DIST_DIR}/doc
cp ${SYMDIFF_DOCUMENTATION_DIR}/symdiff.pdf ${DIST_DIR}/doc

for i in *.md CITATION.cff NOTICE LICENSE; do
cp ../$i ${DIST_DIR}
done


#### Python files and the examples
for i in examples testing
do
cp -R ../$i ${DIST_DIR}
done

# Copy UMFPACK DLL
cp -vf ${UMFPACK_LIBRARY_FILE} ${DIST_PYDLL}/umfpack
strip --strip-unneeded ${DIST_PYDLL}/*.so

COMMIT=`git rev-parse --verify HEAD`
cat <<EOF > ${DIST_DIR}/VERSION
Source available from:
https://github.com/devsim/devsim
commit ${COMMIT}
EOF
