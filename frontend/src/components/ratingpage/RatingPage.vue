<script>
    export default {
        data() {
            return {
            userName: "",
            password: "",
            isTypingUserName: true,
            isNewUser: true,
            };
        },
        computed: {
            newUserConfirmation(){
                return "Please confirm that you agree to submit your ratings under the following username: " + (this.userName)
            },
            existingUserConfirmation(){
                return "Ratings has been found under user: " + (this.userName) + " Please confirm that you agree to continue submitting ratings under the following username: " + (this.userName)
            }
        },
        methods: {
            checkUserName(){
                //TODO: Check if user exists in database
                this.isTypingUserName = false

                //if valid user, next page
                this.$router.push('/ratingpage/graphs')  

            },
            // selectUserName(){
            //     this.isTypingUserName = true
            //     this.userName = ""
            //     this.password = ""
            // },
            // rateGraphs(){
            //     this.isTypingUserName = false
            //     this.$router.push('/ratingpage/graphs')  
            // },
            goToStartPage(){
                this.$router.push('/')  ;
            }
        }
    };
</script>

<template>
    <div id="center">
        <form id="form" v-if="isTypingUserName" v-on:submit.prevent="checkUserName">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                Username
                <input class="inputSpace" type="text" required v-model="userName"> 
            </div>

            <div style="display: flex; justify-content: space-between; align-items: center;">
                Password
                <input class="inputSpace" type="password" required v-model="password"> 
            </div>
            
            <div style="margin-top: 20px; display: flex; justify-content: space-evenly; width: 100%;">
                <button  id="backButton" type="submit" @:click="goToStartPage()"> Back </button>
                <button  id="submitButton" type="submit"> Submit </button>
            </div>
        </form>

        <!-- <div class="confirmation" v-if="isNewUser && !isTypingUserName && !isRatingGraphs" >
            {{ newUserConfirmation }}
            
            <div>
                <button v-on:click="rateGraphs"> Continue </button>
                <button v-on:click="selectUserName"> Back </button>
            </div>
        </div>

        <div class="confirmation" v-if="!isNewUser && !isTypingUserName && !isRatingGraphs">
            {{ existingUserConfirmation }}

            <div>
                <button v-on:click="rateGraphs"> Continue </button>
                <button v-on:click="selectUserName"> Back </button>
            </div>
        </div>             -->
    </div>
</template>



<style>
    #center{
        display: flex;
        flex-direction: column;
        place-content: center;
        place-items: center;
        height: 80vh;
    }

    #form {
        display: flex;
        flex-direction: column;
        /* place-content: center;
        place-items: center; */
    }

    .inputSpace {
        margin: 10px;
        padding: 5px;
        border-radius: 4px;
        border: 2px solid #000000;
    }

    #backButton {
        padding: 5px;
        border-radius: 4px;
        border: 1px solid #000000;
        cursor: pointer;
    }

    #submitButton {
        padding: 5px;
        border-radius: 4px;
        border: 1px solid #000000;
        cursor: pointer;
    }

    /* .confirmation{
        display: flex;
        flex-direction: column;
        place-content: center;
        place-items: center;
        text-align: center;
    } */
</style>