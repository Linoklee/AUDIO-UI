<script>
   import Plotly from 'plotly.js-basic-dist-min';

   export default {
        data() {
            return {
                currentGraphIndex: 0,
                currentX: [],
                currentY: [],
                listofX: [
                    [1, 2, 3, 4, 5],
                    [1, 2, 3, 4, 5]
                ],
                listofY: [
                    [10, 20, 30, 40, 50],
                    [15, 25, 35, 45, 55]
                ],
                
                currentRating: 0,
                ratings: [],

                currentComment: '',
                comment: [],
                
                graphImages: [],

            }
        },
        mounted() {
                //TODO: Get actual graph data
                this.currentX = this.listofX[this.currentGraphIndex];
                this.currentY = this.listofY[this.currentGraphIndex];
                
                // Display using Plotly
                const data = [{x:this.currentX, y:this.currentY, mode:"lines+markers", type:"scatter"}];
                const layout = {title: {text: "Graph " + (this.currentGraphIndex + 1)}, xaxis: {title: {text: "Frequency (Hz)"}}, yaxis: {title: {text: "Hearing Loss (dB HL)"}}};
                
                const config = {scrollZoom:true, displaylogo: false, responsive: true, modeBarButtonsToRemove: ['toImage', 'lasso2d', 'sendChartToCloud', 'select2d']}
                
                Plotly.newPlot(document.getElementById("myPlot"), data, layout, config);

                this.createGraphImages();
        },
        methods: {
            createGraphImages() {
                console.log("Creating graph images...");
                const miniGraph = document.createElement("miniGraph");
                for (let index = 0; index < this.listofX.length; index++) {
                    const data = [{x:this.listofX[index], y:this.listofY[index], mode:"lines"}];
                    if (index == 0) {
                        Plotly.newPlot(miniGraph, data);
                    } else {
                        Plotly.react(miniGraph, data);
                    }
                    
                    Plotly.toImage(miniGraph, {format: 'png', width: 500, height: 400}).then(function(url) {
                        this.graphImages.push(url);
                    }.bind(this));
                }
            },

            changeGraph(index) {
                this.ratings[this.currentGraphIndex] = this.currentRating;
                this.comment[this.currentGraphIndex] = this.currentComment;
                
                this.currentGraphIndex = index;
                this.updateGraph();
                this.currentRating = this.ratings[this.currentGraphIndex];
                this.currentComment = this.comment[this.currentGraphIndex];
            },

            nextGraph() {
                let graphIndex;
                
                if (this.currentGraphIndex >= this.listofX.length - 1) {
                    graphIndex = 0; // Reset to the first graph if at the end
                } else {
                    graphIndex = this.currentGraphIndex + 1;
                }

                this.changeGraph(graphIndex)
            },

            previousGraph() {
                let graphIndex;
                
                if (this.currentGraphIndex <= 0) {
                    graphIndex = this.listofX.length - 1; // Go to the last graph if at the beginning
                } else {
                    graphIndex = this.currentGraphIndex - 1;
                }

                this.changeGraph(graphIndex)
            },
            updateGraph() {
                // Update the graph with new data
                this.currentX = this.listofX[this.currentGraphIndex];
                this.currentY = this.listofY[this.currentGraphIndex];

                const data = [{x:this.currentX, y:this.currentY, mode:"lines+markers", type:"scatter"}];
                const layout = {title: {text: "Graph " + (this.currentGraphIndex + 1)}, xaxis: {title: {text: "Frequency (Hz)"}}, yaxis: {title: {text: "Hearing Loss (dB HL)"}}, showLegend: false};
                Plotly.react(document.getElementById("myPlot"), data, layout);
        },
        clearRatings() {
            if (confirm("Are you sure you want to clear the ratings for this graph?")) {
                this.ratings[this.currentGraphIndex] = 0;
                this.comment[this.currentGraphIndex] = '';
                this.currentRating = 0;
                this.currentComment = '';
            }
        },
        abortSession() {
            if (confirm("Are you sure you want to abort the session? All ratings will be lost.")) {
                this.$router.push('/ratingpage/');
            }
        },

        submitRatings() {
            if (confirm("Are you sure you want to submit your ratings? Only graphs that have been given a rating will be submitted.")) {
                //TODO: Submit the ratings logic here
            }
        }
    }
}
</script>

<template>
    <div id="graphSelector">
        <img id="miniGraph" @click="changeGraph(index)" v-for="(graphImage, index) in graphImages" v-bind:src="graphImage" v-bind:key="graphImage">
    </div>

    <div id="menuBar">
        <button class="menuBarButton" @click="clearRatings"> Clear </button>
        <button class="menuBarButton" @click="abortSession"> Abort </button>
        <button class="menuBarButton" @click="submitRatings"> Submit </button>
    </div>

    <div style="display: flex; justify-content: center; align-items: center; flex-direction: column; margin-top: 20px;">

        <div style="display: flex; flex-direction: row; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 20px;">
            <button @click="previousGraph" class="iterationButton">Previous</button>
            <div style="display: flex; justify-content: center; align-items: center;">
                <div id="myPlot"></div>
            </div>
            <button @click="nextGraph" class="iterationButton">Next</button>
        </div>
        
        <div style="width: 70%; margin-bottom: 20px;">
            <form id="ratings">
                
                <div>
                    <input type="radio" id="1" name="ratings" value="1" class="ratingsButton" v-model="currentRating">
                    <label class="ratingsButton" for="1">1</label>
                </div>   

                <div>
                    <input type="radio" id="2" name="ratings" value="2" class="ratingsButton" v-model="currentRating">
                    <label class="ratingsButton" for="2">2</label>
                </div>

                <div>
                    <input type="radio" id="3" name="ratings" value="3" class="ratingsButton" v-model="currentRating">
                    <label  class="ratingsButton" for="3">3</label>
                </div>

                <div>
                    <input type="radio" id="4" name="ratings" value="4" class="ratingsButton" v-model="currentRating">
                    <label class="ratingsButton" for="4">4</label>
                </div>

                <div>
                    <input type="radio" id="5" name="ratings" value="5" class="ratingsButton" v-model="currentRating">
                    <label class="ratingsButton" for="5">5</label>
                </div>
            </form>
        </div>

        <div style="display: flex; flex-direction: column; justify-content: flex-start; align-items: flex-start; width: 70%">
            <p style="margin-bottom: 3px; padding-left: 3px; margin-top: 0px;"> Comment </p>
            <textarea id="comment-textarea" v-model="currentComment" placeholder="Add comment..."></textarea>
        </div>
    </div>


</template>

<style>
    #graphSelector {
        overflow-x: scroll;
        display: flex;
        flex-direction: row;
        padding-bottom: 10px;
    }

    #miniGraph {
        width: 100px;
        height: 65px;
        cursor: pointer;
        margin: 0px 5px;
        border-radius: 20px;
    }

    #miniGraph:hover {
        background-color: rgb(0, 0, 0);
    }

    #menuBar {
        display: flex;
        justify-content: flex-end;
        align-items: center;
        margin-top: 20px;
    }

    .menuBarButton{
        margin: 0 10px;
        padding: 3px 15px;
        font-size: 65%;
        border-radius: 6px;
        background: none;
        border: 2px solid black;
        cursor: pointer;
    }

    .iterationButton{
        margin-right: 10px; 
        height: 30px;
        width: 70px;
        align-items: center;
        border-radius: 6px;
        background: none;
        border: 2px solid black;
        cursor: pointer;
    }

    #ratings {
        display: flex;
        justify-content: center;
        align-items: center;
        margin-top: 20px;
        margin-bottom: 20px;
    }

 
    .ratingsButton {
        margin: 0 10px;
        padding: 8px 20px;
        font-size: 100%;
        color: rgb(0, 0, 0);
        border-radius: 20px;
        border: 2px solid black;
        cursor: pointer;
    }

    #ratings > div > input {
        opacity: 0;
        position: absolute;
    }

    
    .iterationButton:hover,
    .menuBarButton:hover,
    .ratingsButton:hover {
        background-color: rgba(0, 0, 0, 0.096);
    }

    #ratings > div > input:checked ~ label{
        background-color: rgba(0, 0, 0, 0.288);
    }

    #comment-textarea {
        padding-top: 5px;
        padding-left: 5px;
        padding-right: 0px;
        padding-bottom: 20px;
        width: 99%;
        height: 200px;
        border-radius: 10px;
    }

    textarea {
        resize: none;
    }

    #overlay {
        position: fixed;
        display: none;
        width: 100%;
        height: 100%;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        background-color: rgba(0,0,0,0.5);
        z-index: 2;
        cursor: pointer;
    }

</style>