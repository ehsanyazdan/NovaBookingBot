import asyncio
import re
import aiosqlite
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import Command

# ===============================
# 🔹 PUT YOUR DATA HERE
# ===============================

BOT_TOKEN = "8016940409:AAErxT4zXd008zAExAMlaUfrGQDVxpQjDDo"
ADMIN_ID = 103852038  # PUT YOUR TELEGRAM ID HERE

# ===============================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

DATABASE = "bookings.db"

# Create duration keyboard
duration_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="یک ساعت")],
        [KeyboardButton(text="دو ساعت")],
        [KeyboardButton(text="یک روز کامل")]
    ],
    resize_keyboard=True
)

user_data = {}


# ===============================
# DATABASE SETUP
# ===============================

async def init_db():
    async with aiosqlite.connect(DATABASE) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            duration TEXT,
            full_name TEXT,
            photographer TEXT,
            phone TEXT,
            guests INTEGER,
            screenshot TEXT,
            status TEXT
        )
        """)
        await db.commit()


# ===============================
# START COMMAND
# ===============================

@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "به استودیو عکاسی ما خوش آمدید 📸\n\n"
        "💰 قیمت‌ها:\n"
        "- یک ساعت: ....\n"
        "- دو ساعت: ....\n"
        "- یک روز کامل: ....\n\n"
        "💳 رزرو تا زمان ارسال اسکرین‌شات بیعانه نهایی نمی‌شود.\n\n"
        "لطفاً مدت زمان رزرو را انتخاب کنید:",
        reply_markup=duration_keyboard
    )


# ===============================
# HANDLE DURATION
# ===============================

@dp.message(lambda message: message.text in ["یک ساعت", "دو ساعت", "یک روز کامل"])
async def handle_duration(message: types.Message):
    user_data[message.from_user.id] = {"duration": message.text}
    await message.answer("لطفاً تاریخ را به فرمت YYYY/MM/DD وارد کنید:")


# ===============================
# HANDLE DATE
# ===============================

@dp.message()
async def handle_messages(message: types.Message):
    user_id = message.from_user.id

    if user_id not in user_data:
        return

    data = user_data[user_id]

    # Step 1: Date
    if "date" not in data:
        if not re.match(r"^\d{4}/\d{2}/\d{2}$", message.text):
            await message.answer("❌ فرمت تاریخ اشتباه است. مثال: 2026/03/15")
            return

        try:
            date_obj = datetime.strptime(message.text, "%Y/%m/%d")
            if date_obj.date() < datetime.today().date():
                await message.answer("❌ تاریخ نمی‌تواند گذشته باشد.")
                return
        except:
            await message.answer("❌ تاریخ معتبر نیست.")
            return

        async with aiosqlite.connect(DATABASE) as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM bookings WHERE date = ? AND status != 'rejected'",
                (message.text,)
            )
            count = await cursor.fetchone()

        if count[0] >= 8:
            await message.answer("⚠️ ظرفیت این تاریخ تکمیل شده است. لطفاً تاریخ دیگری وارد کنید.")
            return

        data["date"] = message.text
        await message.answer("نام و نام خانوادگی خود را وارد کنید:")
        return

    # Step 2: Full Name
    if "full_name" not in data:
        data["full_name"] = message.text
        await message.answer("نام عکاس را وارد کنید:")
        return

    # Step 3: Photographer
    if "photographer" not in data:
        data["photographer"] = message.text
        await message.answer("شماره تماس خود را وارد کنید:")
        return

    # Step 4: Phone
    if "phone" not in data:
        data["phone"] = message.text
        await message.answer("تعداد مهمانان را وارد کنید (اگر ندارید 0 وارد کنید):")
        return

    # Step 5: Guests
    if "guests" not in data:
        try:
            data["guests"] = int(message.text)
        except:
            await message.answer("لطفاً فقط عدد وارد کنید.")
            return

        async with aiosqlite.connect(DATABASE) as db:
            await db.execute("""
                INSERT INTO bookings 
                (date, duration, full_name, photographer, phone, guests, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                data["date"],
                data["duration"],
                data["full_name"],
                data["photographer"],
                data["phone"],
                data["guests"],
                "pending"
            ))
            await db.commit()

        await message.answer(
            "✅ اطلاعات ثبت شد.\n\n"
            "لطفاً مبلغ بیعانه را واریز کرده و اسکرین‌شات را ارسال کنید.\n\n"
            "تا زمان تایید پرداخت، رزرو نهایی نیست."
        )

        user_data[user_id]["waiting_screenshot"] = True
        return


# ===============================
# HANDLE SCREENSHOT
# ===============================

@dp.message(lambda message: message.photo)
async def handle_photo(message: types.Message):
    user_id = message.from_user.id

    if user_id not in user_data:
        return

    if "waiting_screenshot" not in user_data[user_id]:
        return

    file_id = message.photo[-1].file_id

    async with aiosqlite.connect(DATABASE) as db:
        await db.execute("""
            UPDATE bookings
            SET screenshot = ?, status = 'pending_review'
            WHERE rowid = (SELECT MAX(rowid) FROM bookings)
        """, (file_id,))
        await db.commit()

    await message.answer("📩 اسکرین‌شات دریافت شد. پس از بررسی اطلاع داده می‌شود.")

    # Notify Admin
    booking = user_data[user_id]
    await bot.send_message(
        ADMIN_ID,
        f"📅 رزرو جدید\n\n"
        f"تاریخ: {booking['date']}\n"
        f"مدت: {booking['duration']}\n"
        f"نام: {booking['full_name']}\n"
        f"عکاس: {booking['photographer']}\n"
        f"شماره: {booking['phone']}\n"
        f"مهمانان: {booking['guests']}"
    )

    await bot.send_photo(ADMIN_ID, file_id)

    del user_data[user_id]


# ===============================
# RUN BOT
# ===============================

async def main():
    await init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
