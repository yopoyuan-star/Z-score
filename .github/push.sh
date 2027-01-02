#!/bin/bash
# 把這次更新的結果推上去。執行期間別人先推了 → 以最新版為底,整個檔案放回去(不逐行合併:網頁會變成新舊混在一起)。
#   docs/ 這次也產生的 → 用這次的;data/ 對方也改過的 → 留對方的,下次更新再補
B=${1:-main}; git config core.quotepath false
C=$(git rev-parse HEAD); P=$(git rev-parse HEAD~1); M=$(git log -1 --format=%s)
for i in 1 2 3 4 5 6; do
  git push -q origin HEAD:"$B" && exit 0
  sleep $((i * 5)); git fetch -q origin "$B" || continue
  git reset -q --hard "origin/$B"
  git diff --name-only --no-renames "$P" "origin/$B" | grep -v '^docs/' | sort > /tmp/theirs
  git diff --name-only --no-renames --diff-filter=d "$P" "$C" | sort | comm -23 - /tmp/theirs > /tmp/put
  git diff --name-only --no-renames --diff-filter=D "$P" "$C" | sort | comm -23 - /tmp/theirs > /tmp/del
  [ -s /tmp/put ] && git checkout "$C" --pathspec-from-file=/tmp/put
  [ -s /tmp/del ] && git rm -q --ignore-unmatch --pathspec-from-file=/tmp/del
  git diff --cached --quiet && exit 0
  git commit -q -m "$M"
done
exit 1
