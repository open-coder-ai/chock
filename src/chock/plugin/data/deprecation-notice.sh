# Says once a day, for all old chock plugins together, that they are deprecated. It judges nothing and always exits 0.
exec 2>&-
__SETTINGS__
[ -n "${HOME:-}" ] || exit 0
state="${XDG_STATE_HOME:-$HOME/.local/state}/chock/deprecation/$client"
day=$(date +%Y%m%d) || exit 0
[ -d "$state" ] || mkdir -p "$state" || exit 0
printf '%s %s %s\n' "$day" "$group" "$turn_on" > "$state/$name.plugin" || exit 0
(set -C; : > "$state/said-$day") || exit 0

# Every old plugin's hook starts at once: wait until no more of them have written their line.
registered() {
  count=0
  for file in "$state"/*.plugin; do
    read -r on_day rest < "$file" && [ "$on_day" = "$day" ] && count=$((count + 1))
  done
}
registered
for _ in 1 2 3 4 5; do
  before=$count
  sleep 0.5 || sleep 1
  registered
  [ "$count" -eq "$before" ] && break
done

all='' to_chock='' to_guidance='' to_scanners='' to_none='' turn=''
add() { eval "$1=\"\${$1:+\$$1, }\$2\""; }
for file in "$state"/*.plugin; do
  read -r on_day to on < "$file" || continue
  [ "$on_day" = "$day" ] || continue
  old=${file##*/}
  old=${old%.plugin}
  case "$old$on" in *[!a-z0-9.-]*) continue ;; esac
  add all "$old"
  case "$to" in
    chock)
      case ", $turn, " in *", $on, "*) ;; *) add turn "$on" ;; esac
      to_chock=yes ;;
    chock-guidance) add to_guidance "$old" ;;
    chock-scanners) add to_scanners "$old" ;;
    none) add to_none "$old" ;;
  esac
done
for file in "$state"/said-*; do
  [ "$file" = "$state/said-$day" ] || rm -f "$file"
done

message="$word_head$all"
[ -n "$to_chock" ] && message="$message$word_chock$turn"
[ -n "$to_guidance" ] && message="$message$word_guidance$to_guidance"
[ -n "$to_scanners" ] && message="$message$word_scanners$to_scanners"
[ -n "$to_none" ] && message="$message$word_none$to_none"
printf '{"systemMessage":"%s%s"}\n' "$message" "$word_tail"
exit 0
