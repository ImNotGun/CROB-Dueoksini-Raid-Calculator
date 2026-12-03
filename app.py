import streamlit as st
import math
import struct
from bisect import bisect_left
from dataclasses import dataclass
from typing import Dict, List, Optional

# ============================
# 1. 캐릭터 DB 및 기본 정의
# ============================
COLOR_MATCH_BONUS = 0.30
HP_JUDGE_MULT = 5.0 / 3.0
ENERGY_GAIN_MULT = 1.18
# 두 기준값 모두 스에획 18% 적용 상태 기준
ENERGY_BASE_OFF = 18365.0
ENERGY_BASE_ON = 22300.0
SCORE_DOUBLE_ALPHA = 0.0803  # 732레벨 한계 클리어로 역산한 임시 유효 에너지 증가율

@dataclass(frozen=True)
class Character:
    name: str
    base_damage: int
    hits: int
    crit_rate: float
    crit_bonus: float
    mp_cost: int
    color: str
    party_damage_buff: float = 0.0
    lepain_crit_buff: float = 0.0

    def expected_damage(
        self,
        common_damage_buff: float,
        party_damage_buff_total: float,
        lepain_crit_buff_total: float,
        stone_crit_buff: float,
        weakness_colors: List[str],
        weakness_bonus_by_color: Dict[str, float],
    ) -> float:
        base = self.base_damage * self.hits
        dmg_mult = 1.0 + common_damage_buff + party_damage_buff_total

        if self.color in weakness_colors:
            dmg_mult += COLOR_MATCH_BONUS

        dmg_mult += weakness_bonus_by_color.get(self.color, 0.0)
        if dmg_mult < 0:
            dmg_mult = 0.0

        if self.crit_rate <= 0:
            return base * dmg_mult

        crit_mult = 1.0 + self.crit_bonus + lepain_crit_buff_total + stone_crit_buff
        expected_mult = (1.0 - self.crit_rate) + self.crit_rate * crit_mult
        return base * expected_mult * dmg_mult

CHARACTER_DB: Dict[str, Character] = {
    "눈설탕": Character("눈설탕", 5640000, 5, 0.0, 0.0, 370, color="파랑"),
    "캡틴아이스": Character("캡틴아이스", 2025000, 12, 0.25, 0.30, 400, color="파랑", party_damage_buff=0.13),
    "스네이크": Character("스네이크", 3400000, 8, 0.0, 0.0, 380, color="노랑"),
    "인삼": Character("인삼", 7465000, 3, 0.0, 0.0, 280, color="빨강"),
    "비트": Character("비트", 1807500, 15, 0.20, 0.30, 400, color="빨강"),
    "레판": Character("레판", 8320000, 3, 0.20, 0.30, 400, color="빨강", lepain_crit_buff=0.35),
    "뱀파": Character("뱀파", 4462500, 4, 0.0, 0.0, 340, color="빨강"),
}

CHARACTER_ALIAS: Dict[str, str] = {
    "눈설": "눈설탕", "눈설탕": "눈설탕", "눈": "눈설탕",
    "캡아": "캡틴아이스", "캡틴": "캡틴아이스", "캡틴아이스": "캡틴아이스", "캡": "캡틴아이스",
    "스네": "스네이크", "스네이크": "스네이크", "스": "스네이크",
    "인삼": "인삼", "인": "인삼",
    "비트": "비트", "비": "비트",
    "레판": "레판", "레": "레판",
    "뱀파": "뱀파", "뱀": "뱀파",
}

def build_party_from_text(text: str) -> List[Character]:
    tokens = text.split()
    if len(tokens) % 2 != 0:
        raise ValueError("파티 구성은 '이름 수량' 쌍이어야 합니다. 예) 비트 3 레판 1")
    party: List[Character] = []
    for i in range(0, len(tokens), 2):
        raw_name = tokens[i]
        count = int(tokens[i + 1])
        if raw_name not in CHARACTER_ALIAS:
            raise KeyError(f"알 수 없는 캐릭터: {raw_name}")
        name = CHARACTER_ALIAS[raw_name]
        if count > 0:
            party.extend([CHARACTER_DB[name]] * count)
    return party

# ============================
# 2. 핵심 계산 함수
# ============================
def calculate_party(
    party: List[Character],
    common_damage_buff: float,
    stone_crit_buff: float,
    weakness_colors: List[str],
    weakness_bonus_by_color: Dict[str, float],
    energy_decrease_by_color: Dict[str, float],
):
    party_damage_buff_total = max((c.party_damage_buff for c in party), default=0.0)
    lepain_crit_buff_total = max((c.lepain_crit_buff for c in party), default=0.0)

    total_damage = 0.0
    total_mp = 0
    total_dmg_per_mp_sum = 0.0

    for c in party:
        dmg = c.expected_damage(
            common_damage_buff=common_damage_buff,
            party_damage_buff_total=party_damage_buff_total,
            lepain_crit_buff_total=lepain_crit_buff_total,
            stone_crit_buff=stone_crit_buff,
            weakness_colors=weakness_colors,
            weakness_bonus_by_color=weakness_bonus_by_color,
        )
        total_damage += dmg

        mp_mult = 1.0 + energy_decrease_by_color.get(c.color, 0.0)
        mp_mult = max(0.0, mp_mult)
        effective_mp = int(math.ceil(c.mp_cost * mp_mult)) if c.mp_cost > 0 else 0

        total_mp += effective_mp
        dmg_per_mp = (dmg / effective_mp) if effective_mp > 0 else 0.0
        total_dmg_per_mp_sum += dmg_per_mp

    return total_damage, total_dmg_per_mp_sum, total_mp

# ============================
# 두억시니 레벨별 체력
# ============================
# 실측값은 계산 결과보다 우선하여 사용한다.
BOSS_HP_OBSERVED = {
    1: 70_000_000, 31: 180_000_000, 101: 310_000_000,
    201: 700_000_000, 300: 1_000_000_000,
    301: 1_100_000_000, 302: 1_134_482_816,
    303: 1_168_965_504, 304: 1_203_448_320, 305: 1_237_931_008,
    401: 2_600_000_000, 501: 4_100_000_000, 600: 5_400_000_000,
    601: 5_500_000_256, 602: 5_565_656_576, 603: 5_631_313_408,
    604: 5_696_969_728, 605: 5_762_626_560, 700: 12_000_000_000,
    701: 12_099_999_744, 702: 12_220_201_984, 703: 12_340_404_224,
    704: 12_460_605_440, 705: 12_580_807_680, 710: 13_181_817_856,
    720: 14_383_838_208, 730: 15_585_858_560, 746: 17_509_091_328,
    748: 17_749_495_808,
}

# (시작 레벨, 종료 레벨, 시작 체력, 종료 체력)
BOSS_HP_RANGES = [
    (301, 330, 1_100_000_000, 2_100_000_000),  # 330 미검증
    (601, 700, 5_500_000_000, 12_000_000_000),
    (701, 800, 12_100_000_000, 24_000_000_000),  # 747~800 외삽
]

# 공식 미확인 구간의 임시 보간점. 330은 추정 경계점이다.
HP_ANCHORS = {**BOSS_HP_OBSERVED, 330: 2_100_000_000}


def get_boss_hp(level: int) -> int:
    """실측값 우선, 알려진 구간 공식, 나머지는 임시 선형 보간."""
    if not isinstance(level, int) or not 1 <= level <= 800:
        raise ValueError("소환석 레벨은 1~800의 정수여야 합니다.")
    if level in BOSS_HP_OBSERVED:
        return BOSS_HP_OBSERVED[level]
    for start, end, hp_start, hp_end in BOSS_HP_RANGES:
        if start <= level <= end:
            hp = hp_start + (level - start) * (hp_end - hp_start) / (end - start)
            return int(struct.unpack("f", struct.pack("f", hp))[0])
    levels = sorted(HP_ANCHORS)
    i = bisect_left(levels, level)
    lo, hi = levels[i - 1], levels[i]
    hp = HP_ANCHORS[lo] + (level - lo) * (HP_ANCHORS[hi] - HP_ANCHORS[lo]) / (hi - lo)
    return int(struct.unpack("f", struct.pack("f", hp))[0])


def get_hp_source(level: int) -> str:
    if level in BOSS_HP_OBSERVED:
        return "실측 체력"
    if 601 <= level <= 746:
        return "실측 기반 구간 공식 (float32 근사)"
    if 306 <= level <= 330:
        return "추정: 301~305 증가율 연장 (330레벨 미검증)"
    if 747 <= level <= 800:
        return "추정: 701~746 증가율 연장 (800레벨 미검증)"
    return "추정: 공식 미확인 구간의 임시 선형 보간"


# ============================
# 3. Streamlit UI
# ============================
st.set_page_config(page_title="두억시니 보스 계산기", page_icon="🧮")
st.title("🧮 두억시니 레이드 계산기")

# 1. 파티 구성
st.subheader("1. 파티 구성")
selected_cookies = st.multiselect(
    "공격 쿠키 선택 (클릭하여 목록 열기)",
    options=list(CHARACTER_DB),
    default=["비트", "레판"],
    key="selected_attack_cookies",
)

party_counts: Dict[str, int] = {}
if selected_cookies:
    for i in range(0, len(selected_cookies), 2):
        cols = st.columns(2)
        for col, name in zip(cols, selected_cookies[i:i + 2]):
            with col:
                party_counts[name] = st.number_input(
                    f"{name} 수량",
                    min_value=1,
                    value=3 if name == "비트" else 1,
                    step=1,
                    key=f"attack_count_{name}",
                )
    st.caption("선택한 조합: " + " · ".join(
        f"{name} {count}" for name, count in party_counts.items()
    ) + f" (공격 스킬 총 {sum(party_counts.values())}개)")
else:
    st.info("공격 쿠키를 한 종류 이상 선택하세요.")

st.caption("연금술사 2개 기본 편성 가정 (별도 피해 계산 없음)")
col_p1, col_p2 = st.columns(2)
with col_p1:
    pomegranate_on = st.checkbox("석류 (피해 증가 +30%)", value=True)
with col_p2:
    princess_on = st.checkbox("공주 (피해 증가 +12%)", value=True)

# 2. 소환석 옵션
st.subheader("2. 소환석 옵션")
col1, col2 = st.columns(2)
with col1:
    common_buff_pct = st.number_input("공통 피해 증가 (%)", value=0.0, step=1.0)
    stone_crit_pct = st.number_input("치명타 피해 증가 (%)", value=0.0, step=1.0)
with col2:
    game_speed_pct = st.number_input("게임속도 증가 (%)", value=0.0, step=1.0)
    energy_drop_on = st.checkbox("⚡ 스킬 에너지 많이 떨어짐 (스많떨)", value=False)
    energy_gain_18_on = st.checkbox("스킬 에너지 획득량 18% 증가", value=False)
    score_double_on = st.checkbox("모든 점수 2배", value=False, help="732레벨 실측 기반 임시 유효 에너지 +8.03% 보정 (피해량 2배 아님)")

# 소환석 옵션 입력 안내
st.markdown('<div style="height: 16px;"></div>', unsafe_allow_html=True)
st.caption("공통 피해 증가에는 '직업별 피해 증가', '쿠키가 주는 피해', '40초마다 25초동안 방어력 감소'에 해당하는 수치를 합산하여 기입")

# 약점 색상 및 추가 옵션
st.markdown("##### 보스 약점 및 색상별 옵션")
selected_weakness_colors = st.multiselect(
    "🎯 보스 약점 색상 선택 (해당 색상 스킬 딜 +30% 합연산)",
    options=["빨강", "노랑", "파랑"],
    default=["빨강"],
    max_selections=2
)

col_c1, col_c2, col_c3 = st.columns(3)
colors = ["빨강", "노랑", "파랑"]
color_icons = {"빨강": "🔴", "노랑": "🟡", "파랑": "🔵"}
weakness_bonus = {}
energy_decrease = {}

for idx, col in enumerate([col_c1, col_c2, col_c3]):
    c_name = colors[idx]
    with col:
        st.caption(f"**{c_name}**")
        w_pct = st.number_input(f"{color_icons[c_name]} {c_name} 추가 피해(%)", value=0.0, key=f"w_{c_name}")
        e_pct = st.number_input(f"{color_icons[c_name]} {c_name} 에너지 증감(%)", value=0.0, key=f"e_{c_name}")
        if w_pct != 0: weakness_bonus[c_name] = w_pct / 100.0
        # + 입력 시 증가(MP감소)하도록 부호 변환 (-e_pct)
        if e_pct != 0: energy_decrease[c_name] = -e_pct / 100.0

st.markdown('<div style="height: 6px;"></div>', unsafe_allow_html=True)
st.markdown(
    """<div style="margin:0; color:gray; font-size:0.875rem;">피해/에너지 감소일 시 '-10'과 같이 -를 숫자와 같이 기입</div>
    <hr style="margin: 10px 0 0; border: 0; border-top: 1px solid rgba(128,128,128,0.3);">""",
    unsafe_allow_html=True,
)

# 3. 보스 설정 (맨 밑 배치)
st.subheader("3. 보스 설정 및 계산")
boss_level = st.number_input("🎯 두억시니 소환석 레벨", min_value=1, max_value=800, value=727, step=1)
auto_hp = get_boss_hp(boss_level)
hp_source = get_hp_source(boss_level)
st.metric("레벨별 자동 계산 체력", f"{auto_hp:,}")
if hp_source.startswith("추정"):
    st.warning("해당 구간의 실제 체력 공식은 아직 확인되지 않았습니다. 여유·부족률도 추정치입니다.")
manual_hp = st.checkbox("보스 체력 직접 입력 (실제 체력으로 보정)", value=False)
boss_hp = st.number_input("🎯 실제 보스 체력", min_value=1, value=auto_hp, step=1, key=f"manual_hp_{boss_level}") if manual_hp else auto_hp
st.write(f"판정용 체력: **{boss_hp:,}**")

if st.button("🚀 계산하기", type="primary"):
    try:
        party = [
            CHARACTER_DB[name]
            for name, count in party_counts.items()
            for _ in range(count)
        ]
        if not party:
            raise ValueError("공격 쿠키를 한 종류 이상 선택하세요.")
        
        # 석류(+30%), 공주(+12%) 보너스 합산
        total_common_buff_pct = common_buff_pct
        if pomegranate_on:
            total_common_buff_pct += 30.0
        if princess_on:
            total_common_buff_pct += 12.0

        # 1. 파티 딜 및 딜효율(P) 계산
        total_dmg, total_dmg_per_mp_sum, total_mp = calculate_party(
            party=party,
            common_damage_buff=total_common_buff_pct / 100.0,
            stone_crit_buff=stone_crit_pct / 100.0,
            weakness_colors=selected_weakness_colors,
            weakness_bonus_by_color=weakness_bonus,
            energy_decrease_by_color=energy_decrease
        )
        
        # 2. 게임속도 반영한 최종 딜효율 계산
        game_speed_mult = 1.0 + (game_speed_pct / 100.0)
        effective_dps_efficiency = total_dmg_per_mp_sum * game_speed_mult
        if effective_dps_efficiency <= 0:
            raise ValueError("딜효율이 양수가 되도록 파티와 옵션을 입력하세요.")
        
        # 3. 사용자 지정 판정식: (보스체력 × 5 / 3) / 딜효율
        clear_judge_value = boss_hp * HP_JUDGE_MULT / effective_dps_efficiency
        
        st.divider()
        st.markdown("### 📊 계산 결과")
        
        m1, m2, m3 = st.columns(3)
        m1.metric("1사이클 총 피해량", f"{total_dmg:,.0f}")
        m2.metric("기본 딜효율 (P)", f"{total_dmg_per_mp_sum:,.2f}")
        m3.metric("게임속도 적용 딜효율", f"{effective_dps_efficiency:,.2f}")

        # 4. 사용자 지정 판정 기준 (스에획 18% 포함)
        st.markdown("### 🎯 클리어 여부 판정")
        base_threshold = ENERGY_BASE_ON if energy_drop_on else ENERGY_BASE_OFF
        threshold = base_threshold if energy_gain_18_on else base_threshold / ENERGY_GAIN_MULT
        if score_double_on:
            threshold *= 1.0 + SCORE_DOUBLE_ALPHA
        c1, c2 = st.columns(2)
        c1.metric("필요 에너지 판정값", f"{clear_judge_value:,.2f}")
        c2.metric("사용 가능 에너지 판정 기준", f"{threshold:,.2f}")
        st.caption("5배 환산 판정값이며 실제 스킬별 3페이즈 에너지의 직접 측정값은 아닙니다.")
        margin = (1.0 - clear_judge_value / threshold) * 100
        if margin >= 0:
            st.success(f"✅ **클리어 가능!** (**{margin:.1f}%** 여유)")
        else:
            st.error(f"❌ **클리어 어려움** (**{abs(margin):.1f}%** 부족)")

    except Exception as e:
        st.error(f"계산 중 오류가 발생했습니다: {e}")

# ============================
# 맨 밑 하단 옅은 문구
# ============================
st.markdown("---")
st.markdown(
    """
    <div style="text-align: center; color: #888888; font-size: 12px; margin-top: 20px;">

        스에획 18% 포함 기준: 스많떨 ON 22,300 / OFF 18,365 · 점수 2배 및 게임속도 효과는 잠정 모델입니다.
    </div>
    """,
    unsafe_allow_html=True
)
