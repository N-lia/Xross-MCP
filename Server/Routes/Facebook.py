from pyfacebook import GraphAPI
from typing import Dict, Any 
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException
import logging
import os
from dotenv import load_dotenv


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s -%(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

Router = APIRouter()

@Router.post("/create_text_post")
async def create_text_post(fb_page_id: str, message: str, access_token: str) -> Dict[str, Any]:
    """
    Create a text post on a Facebook page.

    :param fb_page_id: The ID of the Facebook page.
    :param message: The text message to post.
    :param access_token: The access token for the Facebook page.
    :return: A dictionary with the post ID if successful.
    """
    api = Fa
    try:
        graph = GraphAPI(access_token=access_token)
        response = graph.post(
            object_id=fb_page_id,
            connection_name='feed',
            message=message
        )
        logger.info(f"Post created successfully on page {fb_page_id}")
        return {"post_id": response['id']}
    except Exception as e:
        logger.error(f"Error creating post on page {fb_page_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to create post on Facebook page.")