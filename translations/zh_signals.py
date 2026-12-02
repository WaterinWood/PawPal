# Simplified Chinese: each pet's own normal (services/baseline.py) and "What happened?" outcomes.
ZH_SIGNALS = {
    'What happened?': '后来怎么样了？',
    'Optional: what the vet said': '可选：兽医怎么说',
    "What's normal for %(name)s": '%(name)s 的日常状态',
    'Learned': '已学会',
    'Learning': '学习中',
    "PawPal is learning %(name)s's own normal from daily check-ins: %(n)s of %(need)s days so far. Until then, only the general rules are used.":
        'PawPal 正在通过每日打卡学习 %(name)s 自己的日常状态：目前已有 %(n)s/%(need)s 天。在此之前只使用通用规则。',
    'usually %(word)s (on %(share)s of every 100 days)': '通常为“%(word)s”（每 100 天中约 %(share)s 天）',
    'off about 1 day in %(every)s': '约每 %(every)s 天有 1 天异常',
    'normal every day logged': '记录的每一天都正常',
    'Vomiting': '呕吐',
    'about 1 day in %(every)s': '约每 %(every)s 天 1 次',
    'not once in %(n)s days': '%(n)s 天内一次也没有',
    'about %(kg)s kg': '约 %(kg)s 公斤',
    "Nothing unusual compared with %(name)s's own normal this week. This only covers what you logged. If something worries you, trust your instincts and call your vet.":
        '与 %(name)s 自己的日常状态相比，本周没有发现异常。这只涵盖你记录的内容。如果有什么让你担心，请相信直觉并联系兽医。',
    "This week's appetite and energy answers swing a lot, so they are not compared with the usual.":
        '本周的食欲和精神记录波动很大，因此不与平时比较。',
    'Handled': '已处理',
    'What happened after earlier alerts': '以前的提醒后来怎么样了',
    "Learned only from %(name)s's own check-ins and weigh-ins, comparing this week with %(start)s to %(end)s. Nothing is compared with or shared with other users. This is not a diagnosis.":
        '只根据 %(name)s 自己的打卡和体重记录学习，把本周与 %(start)s 至 %(end)s 进行比较。不会与其他用户比较或共享。这不是诊断。',
    'Usual for %(name)s': '%(name)s 的平时状态',
    'learned from %(start)s to %(end)s': '根据 %(start)s 至 %(end)s 的记录',
    'Earlier alerts and what happened': '以前的提醒及结果',
    'Thanks. This helps PawPal learn which alerts matter.': '谢谢。这能帮助 PawPal 了解哪些提醒真正重要。',
    'Vet found a problem': '兽医发现了问题',
    'Vet said nothing serious': '兽医说没有大碍',
    'Got better on its own': '自己好了',
    'Not real: I tapped wrong': '不是真的：我点错了',
    'Still watching': '还在观察',
    'Normally about 1 day in %(every)s; this week %(k)s of %(m)s days.': '平时约每 %(every)s 天 1 天；本周 %(m)s 天中有 %(k)s 天。',
    'Not once in the %(n)s days PawPal learned from; this week %(k)s of %(m)s days.':
        '在 PawPal 学习的 %(n)s 天里一次也没有；本周 %(m)s 天中有 %(k)s 天。',
    '%(name)s weighs less than usual': '%(name)s 的体重比平时轻',
    '%(name)s weighs more than usual': '%(name)s 的体重比平时重',
    "%(name)s's poop is off more often than usual": '%(name)s 的便便异常比平时多',
    '%(name)s is vomiting more often than usual': '%(name)s 比平时更常呕吐',
    "Compared with %(name)s's own normal, not with other pets. If it continues or comes with other changes, call your vet.":
        '这是与 %(name)s 自己的日常状态比较，而不是与其他宠物比较。如果持续或伴有其他变化，请联系兽医。',
    'A steady change of 5 per cent or more is worth mentioning to your vet, especially in older pets.':
        '体重持续变化 5% 或以上值得告诉兽医，老年宠物尤其如此。',
    '%(name)s is eating less than usual': '%(name)s 吃得比平时少',
    '%(name)s has less energy than usual': '%(name)s 的精神比平时差',
    'Usually about %(usual)s kg (normally within ±%(spread)s kg); %(latest)s kg on %(date)s, %(pct)s.':
        '平时约 %(usual)s 公斤（通常在 ±%(spread)s 公斤内波动）；%(date)s 为 %(latest)s 公斤，%(pct)s。',
    'Usually about %(usual)s kg; %(latest)s kg on %(date)s, %(pct)s.': '平时约 %(usual)s 公斤；%(date)s 为 %(latest)s 公斤，%(pct)s。',
    # signal names (shown via SIGNAL_NAMES)
    'Not eating / no droppings': '不吃东西 / 没有粪便',
    # recent changes next to signals, and coverage
    'Changes around then (worth telling your vet)': '那段时间的变化（值得告诉兽医）',
    'Changes around then': '那段时间的变化',
    "Only %(n)s check-ins in the last 7 days, so PawPal can't compare this week with %(name)s's normal. Check in on the Today page to keep watching.":
        '过去 7 天只有 %(n)s 次打卡，PawPal 无法把本周与 %(name)s 的日常状态比较。请在“今天”页面打卡以继续观察。',
    'Started %(name)s': '开始使用 %(name)s',
    'Stopped %(name)s': '停用 %(name)s',
    'New meal plan: %(food)s': '新饮食计划：%(food)s',
    '%(name)s vaccine': '%(name)s 疫苗',
    '%(kind)s recorded': '记录了%(kind)s',
    'Vet visit: %(title)s': '看兽医：%(title)s',
    'Vet record': '兽医记录',
    # strings that used to skip translation
    '🔥 %(n)s-day check-in streak': '🔥 连续打卡 %(n)s 天',
    'No streak yet': '还没有连续打卡',
    'Stop': '停用',
    'Resume': '恢复',
    'Share': '分享',
    'General': '通用',
    'Unknown brand': '未知品牌',
    'LOST %(species)s: %(name)s near %(area)s. Please share and call if seen:': '寻%(species)s：%(name)s，在 %(area)s 附近走失。请帮忙转发，看到请致电：',
    'LOST %(species)s: %(name)s. Please share and call if seen:': '寻%(species)s：%(name)s。请帮忙转发，看到请致电：',
    # confirm dialogs (now translated)
    'Archive this goal?': '归档这个目标？',
    'Delete this activity?': '删除这条活动？',
    'Are you sure?': '确定吗？',
    'Delete this reminder?': '删除这条提醒？',
    'Delete this post?': '删除这篇帖子？',
    'Delete this comment?': '删除这条评论？',
}
