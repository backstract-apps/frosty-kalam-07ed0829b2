from sqlalchemy.orm import Session, aliased
from database import SessionLocal
from sqlalchemy import and_, or_
from typing import *
from loguru import logger
from fastapi import Request, UploadFile, HTTPException, status
from fastapi.responses import RedirectResponse, StreamingResponse
import models, schemas
import boto3
import jwt
from datetime import datetime, timezone, date, time
import requests
import math
import os
import json
import random
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from agents import (
    Agent,
    Runner,
    RunConfig,
    ModelSettings,
    InputGuardrail,
    OutputGuardrail,
)
import agent_session_store as store


load_dotenv()


def convert_to_datetime(date_string):
    if date_string is None:
        return datetime.now()
    if not date_string.strip():
        return datetime.now()
    if "T" in date_string:
        try:
            return datetime.fromisoformat(date_string.replace("Z", "+00:00"))
        except ValueError:
            date_part = date_string.split("T")[0]
            try:
                return datetime.strptime(date_part, "%Y-%m-%d")
            except ValueError:
                return datetime.now()
    else:
        # Try to determine format based on first segment
        parts = date_string.split("-")
        if len(parts[0]) == 4:
            # Likely YYYY-MM-DD format
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        # Try DD-MM-YYYY format
        try:
            return datetime.strptime(date_string, "%d-%m-%Y")
        except ValueError:
            return datetime.now()

        # Fallback: try YYYY-MM-DD if not already tried
        if len(parts[0]) != 4:
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        return datetime.now()


class SessionStoreAdapter:

    def load_session(self, session_id: str) -> dict:
        return store.load_session_memory(session_id)

    def save_session(self, session_id: str, data: dict) -> None:
        store.save_session_memory(session_id, data)


_memory_adapter = SessionStoreAdapter()


async def agent_create_session(body: str):
    """Start a new chat session."""
    meta = store.create_session(title=body, session_id=body)
    return meta


async def agent_get_history(session_id: str):
    """Return the human-readable message history for a session."""
    if not store.get_session(session_id):
        raise HTTPException(404, "Session not found")
    messages = store.get_chat_history(session_id)
    return {"session_id": session_id, "messages": messages}


async def _agent_generate_title(
    first_message: str, run_config: RunConfig, agent: Agent
) -> str:
    """Ask the LLM for a short 4-word session title from the first user message."""
    try:
        result = await asyncio.wait_for(
            Runner.run(
                agent,
                f"Give a 4-word title (no quotes, no punctuation) that summarises this message: {first_message[:300]}",
                run_config=run_config,
            ),
            timeout=15,
        )
        title = str(result.final_output).strip()[:60]
        return title if title else first_message[:40]
    except Exception:
        return first_message[:40]


async def get_food_items(
    request: Request,
    db: Session,
):

    query = db.query(models.FoodItems)

    food_items_all = query.all()
    food_items_all = (
        [new_data.to_dict() for new_data in food_items_all]
        if food_items_all
        else food_items_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"food_items_all": food_items_all},
    }
    return res


async def get_food_items_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.FoodItems)
    query = query.filter(and_(models.FoodItems.id == id))

    food_items_one = query.first()

    food_items_one = (
        (
            food_items_one.to_dict()
            if hasattr(food_items_one, "to_dict")
            else vars(food_items_one)
        )
        if food_items_one
        else food_items_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"food_items_one": food_items_one},
    }
    return res


async def get_meal_logs(
    request: Request,
    db: Session,
):

    query = db.query(models.MealLogs)

    meal_logs_all = query.all()
    meal_logs_all = (
        [new_data.to_dict() for new_data in meal_logs_all]
        if meal_logs_all
        else meal_logs_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"meal_logs_all": meal_logs_all},
    }
    return res


async def get_meal_logs_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.MealLogs)
    query = query.filter(and_(models.MealLogs.id == id))

    meal_logs_one = query.first()

    meal_logs_one = (
        (
            meal_logs_one.to_dict()
            if hasattr(meal_logs_one, "to_dict")
            else vars(meal_logs_one)
        )
        if meal_logs_one
        else meal_logs_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"meal_logs_one": meal_logs_one},
    }
    return res


async def post_meal_logs(
    request: Request,
    db: Session,
    raw_data: schemas.PostMealLogs,
):
    user_id: Union[int, float] = raw_data.user_id
    food_item_id: Union[int, float] = raw_data.food_item_id
    serving_size_g: float = raw_data.serving_size_g
    meal_type: str = raw_data.meal_type
    logged_at_dt: str = convert_to_datetime(raw_data.logged_at_dt)

    record_to_be_added = {
        "user_id": user_id,
        "meal_type": meal_type,
        "food_item_id": food_item_id,
        "logged_at_dt": logged_at_dt,
        "serving_size_g": serving_size_g,
    }
    new_meal_logs = models.MealLogs(**record_to_be_added)
    db.add(new_meal_logs)
    db.commit()
    db.refresh(new_meal_logs)
    meal_logs_inserted_record = new_meal_logs.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"meal_logs_inserted_record": meal_logs_inserted_record},
    }
    return res


async def put_meal_logs_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutMealLogsId,
):
    id: Union[int, float] = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    food_item_id: Union[int, float] = raw_data.food_item_id
    serving_size_g: float = raw_data.serving_size_g
    meal_type: str = raw_data.meal_type
    logged_at_dt: str = convert_to_datetime(raw_data.logged_at_dt)

    query = db.query(models.MealLogs)
    query = query.filter(and_(models.MealLogs.id == id))
    meal_logs_edited_record = query.first()

    if meal_logs_edited_record:
        for key, value in {
            "id": id,
            "user_id": user_id,
            "meal_type": meal_type,
            "food_item_id": food_item_id,
            "logged_at_dt": logged_at_dt,
            "serving_size_g": serving_size_g,
        }.items():
            setattr(meal_logs_edited_record, key, value)

        db.commit()

        db.refresh(meal_logs_edited_record)

        meal_logs_edited_record = (
            meal_logs_edited_record.to_dict()
            if hasattr(meal_logs_edited_record, "to_dict")
            else vars(meal_logs_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"meal_logs_edited_record": meal_logs_edited_record},
    }
    return res


async def delete_meal_logs_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.MealLogs)
    query = query.filter(and_(models.MealLogs.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        meal_logs_deleted = record_to_delete.to_dict()
    else:
        meal_logs_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"meal_logs_deleted": meal_logs_deleted},
    }
    return res


async def get_recipes(
    request: Request,
    db: Session,
):

    query = db.query(models.Recipes)

    recipes_all = query.all()
    recipes_all = (
        [new_data.to_dict() for new_data in recipes_all] if recipes_all else recipes_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"recipes_all": recipes_all},
    }
    return res


async def get_recipes_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Recipes)
    query = query.filter(and_(models.Recipes.id == id))

    recipes_one = query.first()

    recipes_one = (
        (
            recipes_one.to_dict()
            if hasattr(recipes_one, "to_dict")
            else vars(recipes_one)
        )
        if recipes_one
        else recipes_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"recipes_one": recipes_one},
    }
    return res


async def post_recipes(
    request: Request,
    db: Session,
    raw_data: schemas.PostRecipes,
):
    title: str = raw_data.title
    instructions: str = raw_data.instructions
    total_calories: Union[int, float] = raw_data.total_calories
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "title": title,
        "instructions": instructions,
        "created_at_dt": created_at_dt,
        "total_calories": total_calories,
    }
    new_recipes = models.Recipes(**record_to_be_added)
    db.add(new_recipes)
    db.commit()
    db.refresh(new_recipes)
    recipes_inserted_record = new_recipes.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"recipes_inserted_record": recipes_inserted_record},
    }
    return res


async def put_recipes_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutRecipesId,
):
    id: Union[int, float] = raw_data.id
    title: str = raw_data.title
    instructions: str = raw_data.instructions
    total_calories: Union[int, float] = raw_data.total_calories
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Recipes)
    query = query.filter(and_(models.Recipes.id == id))
    recipes_edited_record = query.first()

    if recipes_edited_record:
        for key, value in {
            "id": id,
            "title": title,
            "instructions": instructions,
            "created_at_dt": created_at_dt,
            "total_calories": total_calories,
        }.items():
            setattr(recipes_edited_record, key, value)

        db.commit()

        db.refresh(recipes_edited_record)

        recipes_edited_record = (
            recipes_edited_record.to_dict()
            if hasattr(recipes_edited_record, "to_dict")
            else vars(recipes_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"recipes_edited_record": recipes_edited_record},
    }
    return res


async def get_profiles(
    request: Request,
    db: Session,
):

    query = db.query(models.Profiles)

    profiles_all = query.all()
    profiles_all = (
        [new_data.to_dict() for new_data in profiles_all]
        if profiles_all
        else profiles_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_all": profiles_all},
    }
    return res


async def get_profiles_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))

    profiles_one = query.first()

    profiles_one = (
        (
            profiles_one.to_dict()
            if hasattr(profiles_one, "to_dict")
            else vars(profiles_one)
        )
        if profiles_one
        else profiles_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_one": profiles_one},
    }
    return res


async def post_profiles(
    request: Request,
    db: Session,
    raw_data: schemas.PostProfiles,
):
    user_id: Union[int, float] = raw_data.user_id
    target_calories: Union[int, float] = raw_data.target_calories
    current_weight: float = raw_data.current_weight
    goal_weight: float = raw_data.goal_weight

    record_to_be_added = {
        "user_id": user_id,
        "goal_weight": goal_weight,
        "current_weight": current_weight,
        "target_calories": target_calories,
    }
    new_profiles = models.Profiles(**record_to_be_added)
    db.add(new_profiles)
    db.commit()
    db.refresh(new_profiles)
    profiles_inserted_record = new_profiles.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_inserted_record": profiles_inserted_record},
    }
    return res


async def put_profiles_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutProfilesId,
):
    id: Union[int, float] = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    target_calories: Union[int, float] = raw_data.target_calories
    current_weight: float = raw_data.current_weight
    goal_weight: float = raw_data.goal_weight

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))
    profiles_edited_record = query.first()

    if profiles_edited_record:
        for key, value in {
            "id": id,
            "user_id": user_id,
            "goal_weight": goal_weight,
            "current_weight": current_weight,
            "target_calories": target_calories,
        }.items():
            setattr(profiles_edited_record, key, value)

        db.commit()

        db.refresh(profiles_edited_record)

        profiles_edited_record = (
            profiles_edited_record.to_dict()
            if hasattr(profiles_edited_record, "to_dict")
            else vars(profiles_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_edited_record": profiles_edited_record},
    }
    return res


async def delete_profiles_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        profiles_deleted = record_to_delete.to_dict()
    else:
        profiles_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_deleted": profiles_deleted},
    }
    return res


async def get_users(
    request: Request,
    db: Session,
):

    query = db.query(models.Users)

    users_all = query.all()
    users_all = (
        [new_data.to_dict() for new_data in users_all] if users_all else users_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_all": users_all},
    }
    return res


async def get_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    users_one = query.first()

    users_one = (
        (users_one.to_dict() if hasattr(users_one, "to_dict") else vars(users_one))
        if users_one
        else users_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_one": users_one},
    }
    return res


async def post_users(
    request: Request,
    db: Session,
    raw_data: schemas.PostUsers,
):
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "email": email,
        "password": password,
        "created_at_dt": created_at_dt,
    }
    new_users = models.Users(**record_to_be_added)
    db.add(new_users)
    db.commit()
    db.refresh(new_users)
    users_inserted_record = new_users.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_inserted_record": users_inserted_record},
    }
    return res


async def post_food_items(
    request: Request,
    db: Session,
    raw_data: schemas.PostFoodItems,
):
    name: str = raw_data.name
    calories_per_100g: Union[int, float] = raw_data.calories_per_100g
    protein_g: float = raw_data.protein_g
    carbs_g: float = raw_data.carbs_g
    fats_g: float = raw_data.fats_g

    record_to_be_added = {
        "name": name,
        "fats_g": fats_g,
        "carbs_g": carbs_g,
        "protein_g": protein_g,
        "calories_per_100g": calories_per_100g,
    }
    new_food_items = models.FoodItems(**record_to_be_added)
    db.add(new_food_items)
    db.commit()
    db.refresh(new_food_items)
    food_items_inserted_record = new_food_items.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"food_items_inserted_record": food_items_inserted_record},
    }
    return res


async def put_food_items_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutFoodItemsId,
):
    id: Union[int, float] = raw_data.id
    name: str = raw_data.name
    calories_per_100g: Union[int, float] = raw_data.calories_per_100g
    protein_g: float = raw_data.protein_g
    carbs_g: float = raw_data.carbs_g
    fats_g: float = raw_data.fats_g

    query = db.query(models.FoodItems)
    query = query.filter(and_(models.FoodItems.id == id))
    food_items_edited_record = query.first()

    if food_items_edited_record:
        for key, value in {
            "id": id,
            "name": name,
            "fats_g": fats_g,
            "carbs_g": carbs_g,
            "protein_g": protein_g,
            "calories_per_100g": calories_per_100g,
        }.items():
            setattr(food_items_edited_record, key, value)

        db.commit()

        db.refresh(food_items_edited_record)

        food_items_edited_record = (
            food_items_edited_record.to_dict()
            if hasattr(food_items_edited_record, "to_dict")
            else vars(food_items_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"food_items_edited_record": food_items_edited_record},
    }
    return res


async def delete_food_items_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.FoodItems)
    query = query.filter(and_(models.FoodItems.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        food_items_deleted = record_to_delete.to_dict()
    else:
        food_items_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"food_items_deleted": food_items_deleted},
    }
    return res


async def delete_recipes_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Recipes)
    query = query.filter(and_(models.Recipes.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        recipes_deleted = record_to_delete.to_dict()
    else:
        recipes_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"recipes_deleted": recipes_deleted},
    }
    return res


async def put_users_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutUsersId,
):
    id: Union[int, float] = raw_data.id
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))
    users_edited_record = query.first()

    if users_edited_record:
        for key, value in {
            "id": id,
            "email": email,
            "password": password,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(users_edited_record, key, value)

        db.commit()

        db.refresh(users_edited_record)

        users_edited_record = (
            users_edited_record.to_dict()
            if hasattr(users_edited_record, "to_dict")
            else vars(users_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_edited_record": users_edited_record},
    }
    return res


async def delete_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        users_deleted = record_to_delete.to_dict()
    else:
        users_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_deleted": users_deleted},
    }
    return res
