tools := "alarm brightness monitor otp player rae_wotd repls startup torrent trello volume weather wk xtrlock-pam"
bin_dir := env_var('HOME') / "bin"

default:
    @just --list

# symlink every tool into ~/bin (idempotent)
install:
    mkdir -p {{bin_dir}}
    for f in {{tools}}; do \
        ln -sf {{justfile_directory()}}/$f {{bin_dir}}/$f; \
        echo "linked {{bin_dir}}/$f -> {{justfile_directory()}}/$f"; \
    done

# run the test suite (wk: fake uv; otp: fake pass; no network)
test:
    uv run --offline --with pytest pytest -q tests
