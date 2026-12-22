# replace the version by running:
# meson rewrite kwargs set project / version $(python scripts/extract_version.py)
project(
  'pymmcore',
  'cpp',
version : '12.5.1.75.1.dev0',
  meson_version : '>=1.4.0',
  default_options : ['cpp_std=c++17']
)

if host_machine.system() == 'darwin'
    add_project_arguments('-U_LIBCPP_ENABLE_ASSERTIONS', language: 'cpp')
endif

py = import('python').find_installation(pure: false)
nanobind_dep = dependency('nanobind', static: true)

# Run a command to get the Python include path
python_include_path = run_command(
    py.full_path(),
    ['-c', 'import sysconfig; print(sysconfig.get_paths()["include"])'],
).stdout().strip()

mmcore_proj = subproject(
    'mmcore',
    default_options: {'default_library': 'static', 'tests': 'disabled', 'docs': 'disabled'},
)
mmcore_dep = mmcore_proj.get_variable('mmcore_dep')

# --------------------------

cpp_args = ['-DMMDEVICE_CLIENT_BUILD']

if host_machine.system() == 'windows'
    cpp_args += ['-DNOMINMAX', '-D_CRT_SECURE_NO_WARNINGS']
endif

if get_option('hold_gil')
    cpp_args += ['-DHOLD_GIL']
endif
if get_option('match_swig')
    cpp_args += ['-DMATCH_SWIG']
endif

# Generate docstrings for CMMCore methods from the doxygen comments in MMCore.cpp
mmcore_docs = custom_target(
    'mmcore_docs',
    input: mmcore_proj.get_variable('mmcore_sources')
        + mmcore_proj.get_variable('mmcore_public_headers'),
    output: 'mmcore_docs.h',
    command: [py, files('scripts/gen_mmcore_docs.py'), '@OUTPUT@', '@INPUT@'],
)

ext_module = py.extension_module(
    '_pymmcore',
    sources: ['src/_pymmcore.cc', mmcore_docs],
    dependencies: [nanobind_dep, mmcore_dep],
    install: true,
    subdir: 'pymmcore',
    cpp_args: cpp_args + ['-DNB_DOMAIN=pymmcore'],
)

# Create stubs using nanobind.stubgen
stub_target = custom_target(
    'generate_stubs',
    input: [ext_module],
    output: '_pymmcore.pyi',
    command: [
        py.full_path(),
        meson.project_source_root() / 'scripts' / 'build_stubs.py',
        '@INPUT@', # path to built extension
        '@OUTPUT@', # write stub to this path
    ],
    build_by_default: true,
    install: true,
    install_dir: py.get_install_dir() / 'pymmcore',
    depends: ext_module,
)

# Copy stub to source tree for development (so Pyright can find it)
custom_target(
    'copy_stubs_to_src',
    input: stub_target,
    output: 'stub_copied_marker',
    command: [
        py.full_path(),
        '-c',
        'import shutil; shutil.copy(r"@INPUT@", r"@0@")'.format(
            meson.project_source_root() / 'src' / 'pymmcore' / '_pymmcore.pyi'
        )
    ],
    build_by_default: true,
    depends: stub_target,
)

# Install the pure-Python package bits
py.install_sources(
    files(
        'src/pymmcore/__init__.py',
        'src/pymmcore/_msvc_runtime.py',
        'src/pymmcore/py.typed',
    ),
    subdir: 'pymmcore',
)

test(
    'test_script',
    py,
    args: ['-m', 'pytest', '--color=yes', '-v'],
    workdir: meson.current_source_dir(),
)
