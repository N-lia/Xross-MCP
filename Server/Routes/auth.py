from fastapi import APIRouter, Request, HTTPException
from pyfacebook import GraphAPI
from typing import Dict, Optional
import requests
import os
import logging
from datetime import datetime, timedelta
import tweepy
import redis
import json

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s -%(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

redis_client = redis.Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=0,
    decode_responses=True  # Get strings instead of bytes
)

router = APIRouter()

# Helper functions for token storage
class TokenStorage:
    
    @staticmethod
    def store_token(platform: str, user_id: str, token_data: dict):
        """
        Store authentication token in Redis
        """
        key = f"{platform}:token:{user_id}"
        
        # Store as JSON
        redis_client.set(
            key,
            json.dumps(token_data),
            ex=token_data.get("expires_in", 3600)  # Auto-expire with TTL
        )
        
        logger.info(f"Stored {platform} token for user {user_id}")
    
    @staticmethod
    def get_token(platform: str, user_id: str) -> Optional[Dict]:
        """
        Retrieve authentication token from Redis
        """
        key = f"{platform}:token:{user_id}"
        token_json = redis_client.get(key)
        
        if not token_json:
            return None
        
        return json.loads(token_json)
    
    @staticmethod
    def delete_token(platform: str, user_id: str):
        """
        Delete authentication token from Redis
        """
        key = f"{platform}:token:{user_id}"
        redis_client.delete(key)
        logger.info(f"Deleted {platform} token for user {user_id}")
    
    @staticmethod
    def check_token_exists(platform: str, user_id: str) -> bool:
        """
        Check if token exists in Redis
        """
        key = f"{platform}:token:{user_id}"
        return redis_client.exists(key) > 0
    
    @staticmethod
    def update_token_expiry(platform: str, user_id: str, expires_in: int):
        """
        Update token TTL in Redis
        """
        key = f"{platform}:token:{user_id}"
        redis_client.expire(key, expires_in)

fb_client_id = os.getenv("FB_CLIENT_ID")
fb_redirect_uri = os.getenv("FB_REDIRECT_URI")
fb_client_secret = os.getenv("FB_CLIENT_SECRET")

LinkedIn_client_id = os.getenv("LinkedIn_CLIENT_ID")
LinkedIn_redirect_uri = os.getenv("LinkedIn_REDIRECT_URI")
LinkedIn_client_secret = os.getenv("LinkedIn_CLIENT_SECRET")

X_client_id = os.getenv("X_CLIENT_ID")
X_redirect_uri = os.getenv("X_REDIRECT_URI")
X_api_secret = os.getenv("X_CLIENT_SECRET")

# FACEBOOK AUTHENTICATION ROUTES

@router.get("/facebook")
async def facebook_login():
    logger.info("Initiating Facebook login process.")

    facebook_login_url =(
        f"https://www.facebook.com/v17.0/dialog/oauth?"
        f"client_id={fb_client_id}&redirect_uri={fb_redirect_uri}&scope=pages_manage_posts,pages_read_engagement"   
    )
    return {
        "message": "Redirect to Facebook for authentication",
        "facebook_login_url": facebook_login_url
        }

@router.get("/facebook/callback")
async def facebook_auth(request: Request):
    logger.info("Handling Facebook authentication callback.")

    auth_code = request.query_params.get("code")
    error = request.query_params.get("error")

    if error:
        raise HTTPException(status_code= 400, detail= f"Error during Facebook authentication: {error}") 
    
    if not auth_code:
        raise HTTPException(status_code= 400, detail= "Authorization code not found in the request.")
    
    logger.info("Authorization code received from Facebook.")

    try:
        token_url = (
        f"https://graph.facebook.com/v17.0/oauth/access_token"
        f"?client_id={fb_client_id}&redirect_uri={fb_redirect_uri}&"
        f"client_secret={fb_client_secret}&code={auth_code}"     
        )

        logger.info("Requesting access token from Facebook.")

        response = requests.get(token_url, timeout=10)
        token_response = response.json()

        if response.status_code != 200:
            logger.error(f"Failed to obtain access token from facebook:{response.status_code}")
            raise HTTPException(status_code= response.status_code, detail= "Failed to obtain access token from Facebook.")
       

        if "access_token" not in token_response:
            logger.error("Access token not found in facebook response")
            raise HTTPException(status_code= 400, detail= "Access token not found in the response from Facebook.")  
        
        access_token = token_response["access_token"]
        expires_in = token_response.get("expires_in", 3600)
        logger.info("Access token obtained successfully from Facebook.")

        api = GraphAPI(access_token=access_token, version="v17.0")
        user_info = api.user.get_info(user_id="me", fields="id,name,email")
        

        token_data = {
            "access_token": access_token,
            "expires_at":  (datetime.now() + timedelta(seconds=expires_in)).isoformat(),
            "obtained_at": datetime.now().isoformat(),
            "user_info": {
                "id": user_info.id,
                "name": user_info.name,
                "email": user_info.email
            }
        }

        TokenStorage.store_token("facebook", user_info.id, token_data)

        return {
            "message": "connected to Facebook successful",
            "user_info": {
                "id": user_info.id,
                "name": user_info.name,
                "email": user_info.email
            }
        }
    except requests.Timeout:
        logger.error("Request to Facebook timed out.")
        raise HTTPException(status_code= 504, detail= "Request to Facebook timed out.")
    except requests.ConnectionError as e:
        logger.error(f"Network error occurred while connecting to Facebook OAuth: {str(e)}.")
        raise HTTPException(status_code= 503, detail= "Network error occurred while connecting to Facebook OAuth.")
    except ValueError:
        logger.error("Invalid response format received from Facebook.")
        raise HTTPException(status_code=500, detail="Invalid response format from provider")
    except requests.RequestException as e:
        logger.error(f"An error occurred while requesting access token: {e}")
        raise HTTPException(status_code= 500, detail= "An error occurred while requesting access token from Facebook.")

# LINKENIN AUTHENTICATION ROUTES

@router.get("/LinkedIn")
async def LinkedIn_login():
    logger.info("Initiating LinkedIn login process.")

    LinkedIn_login_url =(
        f"https://www.LinkedIn.com/oauth/v2/authorization?"
        f"response_type=code&client_id={LinkedIn_client_id}&"
        f"redirect_uri={LinkedIn_redirect_uri}&scope=openid%20profile%20email%20w_member_social"   
    )

    return {
        "message": "Redirect to LinkedIn for authentication",
        "LinkedIn_login_url": LinkedIn_login_url
        }

@router.get("/LinkedIn/callback")
async def LinkedIn_auth(request: Request):
    logger.info("Handling LinkedIn authentication callback.")

    auth_code = request.query_params.get("code")
    error = request.query_params.get("error")
    error_description = request.query_params.get("error_description")

    if error:
        logger.error(f" LinkedIn authentication error: {error} - {error_description}")
        raise HTTPException(status_code= 400, detail= f"Error during LinkedIn authentication: {error} - {error_description}") 
    
    if not auth_code:
        logger.error("Authorization code not found in LinkedIn callback request.")
        raise HTTPException(status_code= 400, detail= "Authorization code not found in the request.")
    
    logger.info("Authorization code received from LinkedIn.")

   

    try:
        logger.info("Exchanging authorization code for access token from LinkedIn.")
        
        response = requests.post(
            "https://www.linkedin.com/oauth/v2/accessToken",
        data = {
            "grant_type": "authorization_code",
            "code": auth_code,
            "redirect_uri": LinkedIn_redirect_uri,
            "client_id": LinkedIn_client_id,
            "client_secret": LinkedIn_client_secret
        },

        headers = {
            "Content-Type": "application/x-www-form-urlencoded"
        },
        timeout=10
        )



        token_response = response.json()

        if response.status_code != 200:
            logger.error(f"Failed to obtain access token from LinkedIn: {response.status_code} - {token_response}")
            raise HTTPException(status_code= response.status_code, detail= "Failed to obtain access token from LinkedIn.")
       

        if "access_token" not in token_response:
            logger.error(f"Access token not found in LinkedIn response:{response.status_code} - {token_response}")
            raise HTTPException(status_code= 400, detail= "Access token not found in the response from LinkedIn.")  
        

        access_token = token_response["access_token"]
        expires_in = token_response.get("expires_in", 5184000) # 60 days default

        logger.info("Access token obtained successfully from LinkedIn.")

        profile_response = requests.get(
            "https://api.linkedin.com/v2/userinfo",
            headers={
                "Authorization": f"Bearer {access_token}"
            },
            timeout=10
        )


        if profile_response.status_code != 200:
        
            logger.error(f"Failed to fetch user information from LinkedIn: {profile_response.status_code} - {profile_response.text}")
            raise HTTPException(status_code=profile_response.status_code, detail="Failed to fetch user information from LinkedIn.")
        
        profile_data = profile_response.json()

        user_id = profile_data.get("sub") # LinkedIn user ID field
        user_name = profile_data.get("name", "")
        user_email = profile_data.get("email")

        if not user_id:
            logger.error(f"User ID not found in LinkedIn profile data: {profile_data}")
            raise HTTPException(status_code=400, detail="User ID not found in LinkedIn profile data.")
        
        logger.info(f"Authenticated successfully")

        token_data = {
            "access_token": access_token,
            "expires_at":  (datetime.now() + timedelta(seconds=expires_in)).isoformat(),
            "obtained_at": datetime.now().isoformat(),
            "user_info": {
                "id": user_id,
                "name": user_name,
                "email": user_email
            }
        }

        TokenStorage.store_token("linkedin", user_id, token_data) 

        return {
            "message": "connected to LinkedIn successful",
            "user_info": {
                "id": user_id,
                "name": user_name,
                "email": user_email
            }
        }
    except requests.Timeout:
        logger.error("Request to LinkedIn timed out.")
        raise HTTPException(status_code= 504, detail= "Request to LinkedIn timed out.")
    except requests.ConnectionError as e:
        logger.error(f"Network error occurred while connecting to LinkedIn OAuth: {str(e)}.")
        raise HTTPException(status_code= 503, detail= "Network error occurred while connecting to LinkedIn OAuth.")
    except requests.RequestException as e:
        logger.error(f"An error occurred while requesting access token from LinkedIn: {e}")
        raise HTTPException(status_code= 500, detail= "An error occurred while requesting access token from LinkedIn.")


# X (TWITTER) AUTHENTICATION ROUTES

@router.get("/X")
async def X_login():
    logger.info("Initiating X login process.")

    try:
        auth = tweepy.OAuth2UserHandler(
            client_id=X_client_id,
            redirect_uri=X_redirect_uri,
            scope=["tweet.read", "tweet.write", "media.write", "users.read", "offline.access"]
        )

        auth_url, state = auth.get_authorization_url()

        logger.info("X authentication URL generated successfully.")
        return {
            "message": "Redirect to X for authentication",
            "X_login_url": auth_url,
            "state": state
        }
    
    except Exception as e:
        logger.error(f"An error occurred while generating X authentication URL: {e}")
        raise HTTPException(status_code= 500, detail= "An error occurred while generating X authentication URL.")
    
@router.get("/X/callback")
async def X_auth(request: Request):
    logger.info("Handling X authentication callback.")

    auth_code = request.query_params.get("code")
    error = request.query_params.get("error")

    if error:
        logger.error(f"X authentication error: {error}")
        raise HTTPException(status_code= 400, detail= f"Error during X authentication: {error}") 
    
    if not auth_code:
        logger.error("Authorization code not found in X callback request.")
        raise HTTPException(status_code= 400, detail= "Authorization code not found in the request.")
    
    logger.info("Authorization code received from X.")

    try:
        auth = tweepy.OAuth2UserHandler(
            client_id=X_client_id,
            redirect_uri=X_redirect_uri,
            scope=["tweet.read", "tweet.write", "media.write", "users.read", "offline.access"]
        )
 
        token_data = auth.fetch_token(code=auth_code)
        access_token = token_data["access_token"]

        client = tweepy.Client(bearer_token=access_token)

        user = client.get_me()
        user_info = {
            "id": user.data.id,
            "name": user.data.name,
            "username": user.data.username
        }

        token_data = {
            "access_token": access_token,
            "refresh_token": token_data.get("refresh_token"),
            "obtained_at": datetime.now().isoformat(),
            "user_info": user_info,
            "expires_at":  (datetime.now() + timedelta(seconds=token_data.get("expires_in", 7200))).isoformat(),
        }

        TokenStorage.store_token("x", str(user_info["id"]), token_data)

        logger.info("X authentication successful.")

        return {
            "message": "connected to X successful",
            "user_info": user_info
        }

    except tweepy.Unauthorized as e:
        logger.error(f"X API unauthorized error: {str(e)}")
        raise HTTPException(status_code=401, detail="Unauthorized access to X API")
    except tweepy.TooManyRequests as e:
        logger.error(f"X API rate limit exceeded: {str(e)}")
        raise HTTPException(status_code=429, detail="X API rate limit exceeded")
    except Exception as e:
        logger.error(f"An error occurred during X authentication: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"An error occurred during X authentication: {str(e)}")