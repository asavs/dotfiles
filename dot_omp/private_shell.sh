# Loaded by ~/.bashrc or ~/.zshrc.
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) export PATH="$HOME/.local/bin:$PATH" ;;
esac

# In ~, OMP moves to a temporary folder and reads only model roles from
# ~/.omp/config.yml unless told otherwise. Subcommands stay untouched.
omp() {
    case "$PWD:${1-}" in
        "$HOME:" | "$HOME:-"*) command omp --allow-home --config "$HOME/.omp/config.yml" "$@" ;;
        *) command omp "$@" ;;
    esac
}
