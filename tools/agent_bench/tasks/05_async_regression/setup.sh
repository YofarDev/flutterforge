#!/usr/bin/env bash
# Plants the regression: HomeCubit loses its latest-request-wins guard.
set -eu
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp "$here/home_cubit_naive.dart" lib/features/home/presentation/bloc/home_cubit.dart
