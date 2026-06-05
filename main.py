import asyncio
import logging
import random
import aiosqlite

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, ChatPermissions
from aiogram.utils.keyboard import InlineKeyboardBuilder

TOKEN = "YOUR_TOKEN"
DB = "bot.db"

bot = Bot(TOKEN)
dp = Dispatcher()

RULES_URL = "https://docs.google.com/document/d/1lZyra7D1qJeUSn99UcS97cp5l2GtEwg70yQm0s3JfUc/edit"

# ---------------- DB ----------------
async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER,
            chat_id INTEGER,
            verified INTEGER DEFAULT 0,
            PRIMARY KEY(user_id, chat_id)
        )
        """)
        await db.commit()

async def set_user(user_id, chat_id, verified=0):
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
        INSERT OR REPLACE INTO users (user_id, chat_id, verified)
        VALUES (?, ?, ?)
        """, (user_id, chat_id, verified))
        await db.commit()

async def is_verified(user_id, chat_id):
    async with aiosqlite.connect(DB) as db:
        cur = await db.execute("""
        SELECT verified FROM users WHERE user_id=? AND chat_id=?
        """, (user_id, chat_id))
        row = await cur.fetchone()
        return row and row[0] == 1

# ---------------- CAPTCHA ----------------
captcha_answers = {}

def captcha_keyboard(user_id):
    a = random.randint(1, 9)
    b = random.randint(1, 9)
    result = a + b

    captcha_answers[user_id] = result

    kb = InlineKeyboardBuilder()
    kb.button(text=str(result), callback_data=f"captcha_ok:{user_id}")
    kb.button(text=str(result + 1), callback_data=f"captcha_fail:{user_id}")
    kb.button(text=str(result - 1), callback_data=f"captcha_fail:{user_id}")
    kb.adjust(3)

    return kb.as_markup(), f"🤖 Реши капчу: {a} + {b} = ?"

# ---------------- RULES BUTTON ----------------
def rules_keyboard(user_id):
    kb = InlineKeyboardBuilder()
    kb.button(text="📖 Я прочитал правила", callback_data=f"rules_ok:{user_id}")
    return kb.as_markup()

# ---------------- NEW MEMBER ----------------
@dp.message(F.new_chat_members)
async def new_member(message: Message):
    for user in message.new_chat_members:

        await set_user(user.id, message.chat.id, 0)

        await bot.restrict_chat_member(
            message.chat.id,
            user.id,
            permissions=ChatPermissions(can_send_messages=False)
        )

        kb, text = captcha_keyboard(user.id)

        await message.answer(
            f"👋 {user.full_name}\n\n{RULES_URL}\n\n{text}",
            reply_markup=kb
        )

# ---------------- CAPTCHA CHECK ----------------
@dp.callback_query(F.data.startswith("captcha_ok"))
async def captcha_ok(call: CallbackQuery):
    user_id = int(call.data.split(":")[1])

    if call.from_user.id != user_id:
        return await call.answer("Это не твоя капча", show_alert=True)

    await call.message.edit_text("✅ Капча пройдена! Теперь правила:")

    await call.message.answer(
        RULES_URL,
        reply_markup=rules_keyboard(user_id)
    )

# ---------------- RULES ACCEPT ----------------
@dp.callback_query(F.data.startswith("rules_ok"))
async def rules_ok(call: CallbackQuery):
    user_id = int(call.data.split(":")[1])

    if call.from_user.id != user_id:
        return await call.answer("Ошибка", show_alert=True)

    chat_id = call.message.chat.id

    await set_user(user_id, chat_id, 1)

    await bot.restrict_chat_member(
        chat_id,
        user_id,
        permissions=ChatPermissions(
            can_send_messages=True,
            can_send_media_messages=True,
            can_send_other_messages=True
        )
    )

    await call.message.answer("✅ Доступ открыт!")
    await call.answer()

# ---------------- DELETE MESSAGES BEFORE VERIFY ----------------
@dp.message()
async def block_messages(message: Message):
    if message.chat.type == "private":
        return

    verified = await is_verified(message.from_user.id, message.chat.id)

    if not verified:
        try:
            await message.delete()
        except:
            pass

# ---------------- ADMIN PANEL ----------------
ADMIN_IDS = [123456789]  # <-- твой Telegram ID

def is_admin(user_id):
    return user_id in ADMIN_IDS

@dp.message(F.text.startswith("/ban"))
async def ban(message: Message):
    if not is_admin(message.from_user.id):
        return

    if not message.reply_to_message:
        return await message.answer("Ответь на сообщение пользователя")

    user_id = message.reply_to_message.from_user.id

    await bot.ban_chat_member(message.chat.id, user_id)
    await message.answer("🚫 Забанен")

@dp.message(F.text.startswith("/mute"))
async def mute(message: Message):
    if not is_admin(message.from_user.id):
        return

    if not message.reply_to_message:
        return

    user_id = message.reply_to_message.from_user.id

    await bot.restrict_chat_member(
        message.chat.id,
        user_id,
        permissions=ChatPermissions(can_send_messages=False)
    )

    await message.answer("🔇 Замьючен")

@dp.message(F.text.startswith("/unmute"))
async def unmute(message: Message):
    if not is_admin(message.from_user.id):
        return

    if not message.reply_to_message:
        return

    user_id = message.reply_to_message.from_user.id

    await bot.restrict_chat_member(
        message.chat.id,
        user_id,
        permissions=ChatPermissions(can_send_messages=True)
    )

    await message.answer("🔊 Размьючен")

# ---------------- START ----------------
async def main():
    await init_db()
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())